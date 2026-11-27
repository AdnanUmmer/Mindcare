from __future__ import annotations

import datetime
from typing import Any

import pytest
from django.utils import timezone

from apps.accounts.models import Role
from apps.catalog.models import Language, Specialty
from apps.clients.models import LanguageAlert
from apps.doctors import services as doctor_services
from apps.doctors.models import DoctorProfile, VerificationAction, VerificationStatus
from apps.scheduling.models import AvailabilityRule

from .conftest import PNG_BYTES

pytestmark = pytest.mark.django_db
SEARCH = "/api/v1/doctors/search/"
PROFILE = "/api/v1/client/profile/"


@pytest.fixture
def make_doctor(make_user: Any) -> Any:
    def _make(
        *,
        languages: tuple[str, ...] = ("en",),
        gender: str = "female",
        fee_video: int | None = 59900,
        fee_chat: int | None = None,
        specialties: tuple[str, ...] = (),
        status: str = VerificationStatus.APPROVED,
        weekday: int | None = 0,
    ) -> DoctorProfile:
        user = make_user(Role.DOCTOR)
        p = user.doctor_profile
        p.gender = gender
        p.fee_video_paise = fee_video
        p.fee_chat_paise = fee_chat
        p.qualification = "M.Phil"
        p.verification_status = status
        p.save()
        p.languages.set(Language.objects.filter(code__in=languages))
        p.specialties.set(Specialty.objects.filter(slug__in=specialties))
        if weekday is not None:
            AvailabilityRule.objects.create(
                doctor=p,
                weekday=weekday,
                start_time=datetime.time(10),
                end_time=datetime.time(12),
                offers_chat=True,
            )
        return p

    return _make


@pytest.fixture
def client_api(as_role: Any) -> Any:
    client, _ = as_role(Role.CLIENT)
    return client


def ids(res: Any) -> list[str]:
    return [d["id"] for d in res.json()["results"]]


def test_only_approved_doctors_with_matching_language(client_api: Any, make_doctor: Any) -> None:
    hindi = make_doctor(languages=("hi", "en"))
    make_doctor(languages=("en",))
    make_doctor(languages=("hi",), status=VerificationStatus.SUBMITTED)
    make_doctor(languages=("hi",), status=VerificationStatus.SUSPENDED)
    res = client_api.post(SEARCH, {"languages": ["hi"]}, format="json")
    assert res.status_code == 200
    assert ids(res) == [str(hindi.id)]


def test_language_is_required_when_profile_has_none(client_api: Any) -> None:
    assert client_api.post(SEARCH, {}, format="json").status_code == 400


def test_defaults_to_profile_languages_and_gender(client_api: Any, make_doctor: Any) -> None:
    f = make_doctor(languages=("ta",), gender="female")
    make_doctor(languages=("ta",), gender="male")
    make_doctor(languages=("en",), gender="female")
    client_api.patch(
        PROFILE, {"preferred_languages": ["ta"], "gender_preference": "female"}, format="json"
    )
    assert ids(client_api.post(SEARCH, {}, format="json")) == [str(f.id)]


def test_no_match_gives_clear_message_and_offers_alert(client_api: Any, make_doctor: Any) -> None:
    make_doctor(languages=("en",))
    body = client_api.post(SEARCH, {"languages": ["ur"]}, format="json").json()
    assert body["results"] == []
    assert body["message"]
    assert body["can_notify_languages"] == ["ur"]


def test_filters_specialty_price_and_session_type(client_api: Any, make_doctor: Any) -> None:
    Specialty.objects.create(slug="anxiety", name="Anxiety")
    cheap = make_doctor(fee_video=49900, specialties=("anxiety",))
    make_doctor(fee_video=150000, specialties=("anxiety",))
    make_doctor(fee_video=49900)
    chat = make_doctor(fee_video=None, fee_chat=39900, specialties=("anxiety",))
    res = client_api.post(
        SEARCH,
        {"languages": ["en"], "specialty": "anxiety", "max_fee_paise": 60000},
        format="json",
    )
    assert ids(res) == [str(cheap.id)]
    res = client_api.post(
        SEARCH, {"languages": ["en"], "specialty": "anxiety", "session_type": "chat"}, format="json"
    )
    assert ids(res) == [str(chat.id)]


def test_available_on_filter(client_api: Any, make_doctor: Any) -> None:
    today = timezone.localdate()
    monday = today + datetime.timedelta(days=(7 - today.weekday()) % 7 + 7)
    mon = make_doctor(weekday=0)
    make_doctor(weekday=2)
    res = client_api.post(
        SEARCH, {"languages": ["en"], "available_on": monday.isoformat()}, format="json"
    )
    assert ids(res) == [str(mon.id)]


def test_my_doctor_is_listed_first(client_api: Any, make_doctor: Any) -> None:
    a = make_doctor()
    b = make_doctor(weekday=None)  # no availability: would otherwise sort last
    client_api.patch(PROFILE, {"my_doctor": str(b.id)}, format="json")
    res = client_api.post(SEARCH, {"languages": ["en"]}, format="json")
    assert ids(res) == [str(b.id), str(a.id)]
    assert res.json()["results"][0]["is_my_doctor"] is True


def test_results_never_include_contact_details(client_api: Any, make_doctor: Any) -> None:
    d = make_doctor()
    res = client_api.post(SEARCH, {"languages": ["en"]}, format="json")
    text = res.content.decode()
    assert d.user.email not in text and d.user.phone not in text
    detail = client_api.get(f"/api/v1/doctors/{d.id}/").content.decode()
    assert d.user.email not in detail and d.user.phone not in detail


def test_unapproved_doctor_detail_and_slots_are_hidden(client_api: Any, make_doctor: Any) -> None:
    d = make_doctor(status=VerificationStatus.SUBMITTED)
    assert client_api.get(f"/api/v1/doctors/{d.id}/").status_code == 404
    assert client_api.get(f"/api/v1/doctors/{d.id}/slots/").status_code == 404


def test_slots_endpoint(client_api: Any, make_doctor: Any) -> None:
    d = make_doctor()
    today = timezone.localdate()
    monday = today + datetime.timedelta(days=(7 - today.weekday()) % 7 + 7)
    res = client_api.get(
        f"/api/v1/doctors/{d.id}/slots/?session_type=video&from={monday.isoformat()}&days=1"
    )
    assert res.status_code == 200
    assert [s[11:16] for s in res.json()["slots"]] == ["10:00", "11:00"]
    assert client_api.get(f"/api/v1/doctors/{d.id}/slots/?session_type=audio").status_code == 400


def test_photo_served_only_for_approved_doctors(client_api: Any, make_doctor: Any) -> None:
    d = make_doctor(status=VerificationStatus.DRAFT)
    doctor_services.store_document(d, "photo", PNG_BYTES)
    assert client_api.get(f"/api/v1/doctors/{d.id}/photo/").status_code == 404
    DoctorProfile.objects.filter(pk=d.pk).update(verification_status=VerificationStatus.APPROVED)
    res = client_api.get(f"/api/v1/doctors/{d.id}/photo/")
    assert res.status_code == 200 and res.content == PNG_BYTES
    assert res["Content-Type"] == "image/png"


# --- Client profile and language alerts ------------------------------------------


def test_client_profile_rejects_unapproved_my_doctor(client_api: Any, make_doctor: Any) -> None:
    d = make_doctor(status=VerificationStatus.SUBMITTED)
    assert client_api.patch(PROFILE, {"my_doctor": str(d.id)}, format="json").status_code == 400


def test_client_profile_is_audited_without_content(client_api: Any) -> None:
    from apps.audit.models import AuditLog

    client_api.patch(PROFILE, {"preferred_languages": ["hi"]}, format="json")
    log = AuditLog.objects.get(action="client_profile.update")
    assert log.metadata == {"fields_changed": ["preferred_languages"]}


def test_language_alert_lifecycle(client_api: Any, make_user: Any, as_role: Any) -> None:
    res = client_api.post("/api/v1/client/language-alerts/", {"language": "ur"}, format="json")
    assert res.status_code == 201
    # Duplicate open alert is idempotent.
    again = client_api.post("/api/v1/client/language-alerts/", {"language": "ur"}, format="json")
    assert again.status_code == 200
    assert LanguageAlert.objects.count() == 1

    # A newly approved Urdu-speaking doctor marks the alert as matched.
    admin_client, admin = as_role(Role.ADMIN)
    doc = make_user(Role.DOCTOR).doctor_profile
    doc.languages.set(Language.objects.filter(code="ur"))
    DoctorProfile.objects.filter(pk=doc.pk).update(verification_status=VerificationStatus.SUBMITTED)
    doctor_services.transition(doc, VerificationAction.APPROVE, actor=admin)
    item = client_api.get("/api/v1/client/language-alerts/").json()[0]
    assert item["matched_at"] is not None


def test_client_cannot_delete_someone_elses_alert(client_api: Any, as_role: Any) -> None:
    other, _ = as_role(Role.CLIENT)
    aid = other.post("/api/v1/client/language-alerts/", {"language": "ur"}, format="json").json()[
        "id"
    ]
    assert client_api.delete(f"/api/v1/client/language-alerts/{aid}/").status_code == 404
