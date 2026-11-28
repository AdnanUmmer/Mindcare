"""The public doctor directory (decision of 2026-11-28).

Anyone, signed in or not, can browse approved doctors, their profiles, photos, open
times and reviews. What stays protected:
- Only approved doctors appear; contact details never do.
- Visitors can only read: nothing here changes data.
- Every directory endpoint is rate-limited.
- Booking, paying and everything else still needs a signed-in client.
"""

from __future__ import annotations

import uuid
from typing import Any

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.catalog.models import Specialty
from apps.clients import views as directory
from apps.doctors import services as doctor_services
from apps.doctors.models import DoctorProfile, VerificationStatus
from apps.reviews.models import Review
from apps.reviews.views import PublicDoctorReviewsView

from .conftest import PNG_BYTES
from .test_reviews import finished_booking

pytestmark = pytest.mark.django_db

SEARCH = "/api/v1/doctors/search/"


@pytest.fixture
def visitor() -> APIClient:
    return APIClient()


def ids(res: Any) -> list[str]:
    assert res.status_code == 200, res.content
    return [d["id"] for d in res.json()["results"]]


def test_visitor_can_browse_profiles_photos_times_and_reviews(
    visitor: APIClient, make_doctor: Any
) -> None:
    d = make_doctor(status=VerificationStatus.DRAFT)
    doctor_services.store_document(d, "photo", PNG_BYTES)  # photos are added before review
    DoctorProfile.objects.filter(pk=d.pk).update(verification_status=VerificationStatus.APPROVED)
    assert ids(visitor.post(SEARCH, {}, format="json")) == [str(d.id)]
    assert visitor.get(f"/api/v1/doctors/{d.id}/").status_code == 200
    assert visitor.get(f"/api/v1/doctors/{d.id}/slots/").status_code == 200
    assert visitor.get(f"/api/v1/doctors/{d.id}/photo/").content == PNG_BYTES
    assert visitor.get(f"/api/v1/doctors/{d.id}/reviews/").status_code == 200


@pytest.mark.parametrize(
    "status", [VerificationStatus.DRAFT, VerificationStatus.SUBMITTED, VerificationStatus.SUSPENDED]
)
def test_visitor_never_sees_unapproved_doctors(
    visitor: APIClient, make_doctor: Any, status: str
) -> None:
    d = make_doctor(status=status)
    assert ids(visitor.post(SEARCH, {}, format="json")) == []
    for path in ("", "slots/", "photo/", "reviews/"):
        assert visitor.get(f"/api/v1/doctors/{d.id}/{path}").status_code == 404


def test_visitor_sees_no_contact_details(visitor: APIClient, make_doctor: Any) -> None:
    d = make_doctor()
    pages = [
        visitor.post(SEARCH, {}, format="json"),
        visitor.get(f"/api/v1/doctors/{d.id}/"),
        visitor.get(f"/api/v1/doctors/{d.id}/reviews/"),
    ]
    for page in pages:
        text = page.content.decode()
        assert d.user.email not in text and d.user.phone not in text


@pytest.mark.parametrize("method", ["put", "patch", "delete"])
def test_visitor_cannot_write(visitor: APIClient, make_doctor: Any, method: str) -> None:
    d = make_doctor()
    for url in (f"/api/v1/doctors/{d.id}/", f"/api/v1/doctors/{d.id}/reviews/", SEARCH):
        assert getattr(visitor, method)(url, {}, format="json").status_code in (403, 405)


def test_booking_still_needs_a_signed_in_client(visitor: APIClient, make_doctor: Any) -> None:
    d = make_doctor()
    res = visitor.post(
        "/api/v1/client/bookings/",
        {"doctor": str(d.id), "session_type": "video", "start_at": "2030-01-07T04:30:00Z"},
        format="json",
    )
    assert res.status_code == 403


def test_visitor_can_read_languages_and_specialties(visitor: APIClient) -> None:
    for url in ("/api/v1/catalog/languages/", "/api/v1/catalog/specialties/"):
        assert visitor.get(url).status_code == 200
        assert visitor.post(url, {}, format="json").status_code in (403, 405)


def test_every_directory_endpoint_is_rate_limited() -> None:
    from apps.catalog.views import LanguageListView, SpecialtyListView

    for view in (LanguageListView, SpecialtyListView):
        assert view.throttle_scope == "directory", view
    assert "directory" in settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
    for view in (
        directory.DoctorSearchView,
        directory.PublicDoctorDetailView,
        directory.DoctorSlotsView,
        directory.DoctorPhotoView,
        PublicDoctorReviewsView,
    ):
        assert view.throttle_scope == "directory", view


# --- Filters and sorting -----------------------------------------------------------------


def test_chosen_language_never_shows_mismatches(visitor: APIClient, make_doctor: Any) -> None:
    hi = make_doctor(languages=("hi",))
    make_doctor(languages=("ta",))
    assert ids(visitor.post(SEARCH, {"languages": ["hi"]}, format="json")) == [str(hi.id)]


def test_any_session_type_includes_chat_only_doctors_and_caps_each_fee(
    visitor: APIClient, make_doctor: Any
) -> None:
    video = make_doctor(fee_video=59900)
    chat = make_doctor(fee_video=None, fee_chat=39900)
    pricey = make_doctor(fee_video=150000, fee_chat=None)
    any_type = {"session_type": "any"}
    assert sorted(ids(visitor.post(SEARCH, any_type, format="json"))) == sorted(
        [str(video.id), str(chat.id), str(pricey.id)]
    )
    capped = ids(visitor.post(SEARCH, {**any_type, "max_fee_paise": 60000}, format="json"))
    assert sorted(capped) == sorted([str(video.id), str(chat.id)])
    assert ids(visitor.post(SEARCH, {"session_type": "chat"}, format="json")) == [str(chat.id)]


def test_sort_by_price(visitor: APIClient, make_doctor: Any) -> None:
    mid = make_doctor(fee_video=69900)
    low = make_doctor(fee_video=49900)
    high = make_doctor(fee_video=99900)
    body = {"session_type": "video", "sort": "price_low"}
    assert ids(visitor.post(SEARCH, body, format="json")) == [
        str(low.id),
        str(mid.id),
        str(high.id),
    ]
    body["sort"] = "price_high"
    assert ids(visitor.post(SEARCH, body, format="json")) == [
        str(high.id),
        str(mid.id),
        str(low.id),
    ]


def test_sort_by_rating_ignores_hidden_reviews(
    visitor: APIClient, make_doctor: Any, make_user: Any
) -> None:
    from django.utils import timezone

    good, ok, none = make_doctor(), make_doctor(), make_doctor()
    client = make_user(Role.CLIENT)
    for hour, (doc, rating, hidden) in enumerate(
        [(good, 5, False), (ok, 4, False), (ok, 5, True)], start=10
    ):
        b = finished_booking(client, doc, hour=hour)
        Review.objects.create(
            booking=b,
            client=client,
            doctor=doc,
            rating=rating,
            hidden_at=timezone.now() if hidden else None,
        )
    res = visitor.post(SEARCH, {"sort": "rating"}, format="json")
    assert ids(res) == [str(good.id), str(ok.id), str(none.id)]
    by_id = {d["id"]: d for d in res.json()["results"]}
    assert by_id[str(ok.id)]["rating_average"] == 4 and by_id[str(ok.id)]["review_count"] == 1


def test_signed_in_clients_doctor_still_comes_first(as_role: Any, make_doctor: Any) -> None:
    client, _ = as_role(Role.CLIENT)
    cheap, mine = make_doctor(fee_video=39900), make_doctor(fee_video=99900)
    client.patch("/api/v1/client/profile/", {"my_doctor": str(mine.id)}, format="json")
    res = client.post(SEARCH, {"sort": "price_low"}, format="json")
    assert ids(res)[:2] == [str(mine.id), str(cheap.id)]


def test_unknown_sort_or_session_type_is_rejected(visitor: APIClient) -> None:
    assert visitor.post(SEARCH, {"sort": "random"}, format="json").status_code == 400
    assert visitor.post(SEARCH, {"session_type": "audio"}, format="json").status_code == 400


def test_specialty_filter_for_visitors(visitor: APIClient, make_doctor: Any) -> None:
    Specialty.objects.create(slug="sleep", name="Sleep")
    s = make_doctor(specialties=("sleep",))
    make_doctor()
    assert ids(visitor.post(SEARCH, {"specialty": "sleep"}, format="json")) == [str(s.id)]
    assert visitor.get(f"/api/v1/doctors/{uuid.uuid4()}/").status_code == 404
