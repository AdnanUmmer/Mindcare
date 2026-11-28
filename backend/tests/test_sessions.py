"""Milestone 6: live sessions, chat and clinical notes.

The rules under test (CLAUDE.md rules 1–3 and decisions of 2026-11-28):
- admins can never read notes or chat, through any endpoint or the service layer;
- notes are readable only by the doctor who wrote them, and are append-only;
- chat is between the booking's doctor and client, sendable only while the session is
  open, readable by both afterwards;
- everything clinical is ciphertext at rest, and no content reaches the audit log or logs;
- 100ms gets no names or user IDs.
"""

from __future__ import annotations

import base64
import datetime
import json
import logging
from typing import Any

import pytest
from asgiref.sync import async_to_sync, sync_to_async
from channels.testing import WebsocketCommunicator
from django.core.management import call_command
from django.db import connection
from rest_framework.test import APIClient

from apps.accounts.models import Role
from apps.audit.models import AuditLog
from apps.bookings.models import Booking, BookingStatus
from apps.catalog.models import CancellationRule, PlatformSettings
from apps.clinical import services as clinical
from apps.clinical.models import AppendOnlyError, ChatMessage, ClinicalNote
from apps.consultations.models import Session

from .booking_fixtures import *  # noqa: F403 - registers fixtures
from .booking_fixtures import at, slot_day
from .conftest import login

pytestmark = pytest.mark.django_db

SECRET_NOTE = "Client described panic attacks at work"
SECRET_CHAT = "I have been feeling very low this week"


class FakeVideo:
    def __init__(self) -> None:
        self.rooms: list[str] = []
        self.tokens: list[dict[str, Any]] = []

    def create_room(self, name: str) -> str:
        self.rooms.append(name)
        return f"room{len(self.rooms):04d}"

    def auth_token(self, *, room_id: str, role: str, peer_id: str, expires_in: int) -> str:
        self.tokens.append(
            {"room_id": room_id, "role": role, "peer_id": peer_id, "expires_in": expires_in}
        )
        return f"token-{role}"


@pytest.fixture
def video(monkeypatch: Any) -> FakeVideo:
    fake = FakeVideo()
    monkeypatch.setattr("apps.consultations.video.get_video_gateway", lambda: fake)
    return fake


@pytest.fixture
def parties(make_user: Any, bookable_doctor: Any) -> dict[str, Any]:
    client_user = make_user(Role.CLIENT, display_name="Asha")
    doctor = bookable_doctor()
    return {"client": client_user, "doctor": doctor}


def make_booking(
    parties: dict[str, Any],
    *,
    hour: int = 10,
    kind: str = "video",
    status: str = BookingStatus.CONFIRMED,
) -> Booking:
    start = at(slot_day(), hour)
    return Booking.objects.create(
        client=parties["client"],
        doctor=parties["doctor"],
        session_type=kind,
        start_at=start,
        end_at=start + datetime.timedelta(minutes=50),
        status=status,
        fee_paise=60000,
        commission_bps=1500,
        platform_settings=PlatformSettings.current(),
        cancellation_rule=CancellationRule.current(),
    )


def as_party(parties: dict[str, Any], who: str) -> APIClient:
    user = parties["client"] if who == "client" else parties["doctor"].user
    return login(APIClient(), user)


@pytest.fixture
def booking(parties: dict[str, Any]) -> Booking:
    return make_booking(parties)


def open_now(clock: Any, minute: int = 5) -> None:
    clock(at(slot_day(), 10, minute))


# --- Permission matrix -------------------------------------------------------------------


@pytest.mark.parametrize(
    "method,path,allowed",
    [
        ("get", "/api/v1/sessions/{b}/", {"client", "doctor"}),
        ("post", "/api/v1/sessions/{b}/join/", {"client", "doctor"}),
        ("get", "/api/v1/sessions/{b}/messages/", {"client", "doctor"}),
        ("post", "/api/v1/sessions/{b}/messages/", {"client", "doctor"}),
        ("get", "/api/v1/doctor/bookings/{b}/notes/", {"doctor"}),
        ("post", "/api/v1/doctor/bookings/{b}/notes/", {"doctor"}),
        ("post", "/api/v1/doctor/notes/{b}/amend/", {"doctor"}),
    ],
)
def test_role_matrix(
    api: Any, as_role: Any, method: str, path: str, allowed: set[str], booking: Booking
) -> None:
    url = path.format(b=booking.id)
    assert getattr(api, method)(url, {}, format="json").status_code == 403
    for role in ("client", "doctor", "admin"):
        client, _ = as_role(role)
        status = getattr(client, method)(url, {}, format="json").status_code
        if role in allowed:
            # A stranger in the right role sees nothing, exactly like a missing booking.
            assert status in (400, 404), (role, url, status)
        else:
            assert status == 403, (role, url, status)
    doctor_no_mfa, _ = as_role("doctor", verified=False)
    assert getattr(doctor_no_mfa, method)(url, {}, format="json").status_code == 403


# --- Clinical notes ------------------------------------------------------------------------


def test_note_is_encrypted_at_rest_and_readable_by_its_author(
    parties: dict[str, Any], booking: Booking
) -> None:
    doc = as_party(parties, "doctor")
    url = f"/api/v1/doctor/bookings/{booking.id}/notes/"
    res = doc.post(url, {"body": SECRET_NOTE}, format="json")
    assert res.status_code == 201, res.content
    assert doc.get(url).json()[0]["body"] == SECRET_NOTE

    with connection.cursor() as cur:
        cur.execute("SELECT body FROM clinical_clinicalnote")
        [(stored,)] = cur.fetchall()
    assert SECRET_NOTE not in stored and "panic" not in base64.b64decode(stored).decode(
        errors="ignore"
    )


def test_only_the_writing_doctor_reads_notes(
    parties: dict[str, Any], booking: Booking, bookable_doctor: Any, make_user: Any
) -> None:
    as_party(parties, "doctor").post(
        f"/api/v1/doctor/bookings/{booking.id}/notes/", {"body": SECRET_NOTE}, format="json"
    )
    # The same client with a different doctor: that doctor sees none of these notes.
    other = {"client": parties["client"], "doctor": bookable_doctor()}
    other_booking = make_booking(other, hour=11)
    other_doc = as_party(other, "doctor")
    assert other_doc.get(f"/api/v1/doctor/bookings/{booking.id}/notes/").status_code == 404
    assert other_doc.get(f"/api/v1/doctor/bookings/{other_booking.id}/notes/").json() == []
    # The client can't read notes (decision 2026-11-28: via a DPDP request only).
    assert (
        as_party(parties, "client").get(f"/api/v1/doctor/bookings/{booking.id}/notes/").status_code
        == 403
    )


def test_admin_is_refused_by_the_service_layer_too(
    parties: dict[str, Any], booking: Booking, make_user: Any
) -> None:
    as_party(parties, "doctor").post(
        f"/api/v1/doctor/bookings/{booking.id}/notes/", {"body": SECRET_NOTE}, format="json"
    )
    admin = make_user(Role.ADMIN)
    with pytest.raises(clinical.ClinicalAccessDenied):
        clinical.notes_for_booking_client(admin, booking)
    with pytest.raises(clinical.ClinicalAccessDenied):
        clinical.messages(admin, booking)
    with pytest.raises(clinical.ClinicalAccessDenied):
        clinical.add_note(admin, booking, "x")
    assert AuditLog.objects.filter(action="clinical.access_denied", actor=admin).count() == 3


def test_admin_has_no_route_to_clinical_content(
    as_role: Any, parties: dict[str, Any], booking: Booking
) -> None:
    as_party(parties, "doctor").post(
        f"/api/v1/doctor/bookings/{booking.id}/notes/", {"body": SECRET_NOTE}, format="json"
    )
    admin, _ = as_role(Role.ADMIN)
    pages = [
        f"/api/v1/admin/bookings/{booking.id}/",
        "/api/v1/admin/bookings/",
        "/api/v1/admin/audit-log/",
        f"/api/v1/admin/clients/{parties['client'].id}/",
    ]
    for page in pages:
        assert SECRET_NOTE not in admin.get(page).content.decode()


def test_notes_are_append_only(parties: dict[str, Any], booking: Booking) -> None:
    doc = as_party(parties, "doctor")
    first = doc.post(
        f"/api/v1/doctor/bookings/{booking.id}/notes/", {"body": "First version"}, format="json"
    ).json()
    res = doc.post(
        f"/api/v1/doctor/notes/{first['id']}/amend/", {"body": "Corrected version"}, format="json"
    )
    assert res.status_code == 201 and res.json()["amends"] == first["id"]
    bodies = [n["body"] for n in doc.get(f"/api/v1/doctor/bookings/{booking.id}/notes/").json()]
    assert bodies == ["First version", "Corrected version"]  # the original is kept

    note = ClinicalNote.objects.get(pk=first["id"])
    note.body = "tampered"
    with pytest.raises(AppendOnlyError):
        note.save()
    with pytest.raises(AppendOnlyError):
        note.delete()
    with pytest.raises(AppendOnlyError):
        ClinicalNote.objects.all().delete()
    with pytest.raises(AppendOnlyError):
        ClinicalNote.objects.update(body="x")


def test_ciphertext_moved_to_another_row_does_not_decrypt(
    parties: dict[str, Any], booking: Booking
) -> None:
    doc = as_party(parties, "doctor")
    url = f"/api/v1/doctor/bookings/{booking.id}/notes/"
    doc.post(url, {"body": "one"}, format="json")
    doc.post(url, {"body": "two"}, format="json")
    first, second = ClinicalNote.objects.order_by("created_at")
    with connection.cursor() as cur:
        cur.execute(
            "UPDATE clinical_clinicalnote SET body = %s WHERE id = %s", [first.body, second.id]
        )
    res = doc.get(url)
    # The AAD binds each body to its own row, so the swapped ciphertext fails to decrypt
    # and nothing is shown, rather than showing note one as note two.
    assert res.status_code == 500
    assert "one" not in res.content.decode()


def test_no_notes_for_unpaid_bookings(parties: dict[str, Any]) -> None:
    pending = make_booking(parties, status=BookingStatus.PENDING_PAYMENT)
    res = as_party(parties, "doctor").post(
        f"/api/v1/doctor/bookings/{pending.id}/notes/", {"body": "x"}, format="json"
    )
    assert res.status_code == 404


def test_clinical_content_never_reaches_audit_or_logs(
    parties: dict[str, Any], booking: Booking, clock: Any, caplog: Any
) -> None:
    caplog.set_level(logging.DEBUG)
    open_now(clock)
    doc = as_party(parties, "doctor")
    client = as_party(parties, "client")
    doc.post(f"/api/v1/doctor/bookings/{booking.id}/notes/", {"body": SECRET_NOTE}, format="json")
    client.post(f"/api/v1/sessions/{booking.id}/messages/", {"body": SECRET_CHAT}, format="json")
    doc.get(f"/api/v1/sessions/{booking.id}/messages/")
    everything = json.dumps(list(AuditLog.objects.values("action", "metadata", "target_type")))
    assert SECRET_NOTE not in everything and SECRET_CHAT not in everything
    assert SECRET_NOTE not in caplog.text and SECRET_CHAT not in caplog.text
    actions = set(AuditLog.objects.values_list("action", flat=True))
    assert {"clinical_note.create", "chat.send", "chat.read"} <= actions


# --- Session window and video ------------------------------------------------------------


def test_join_window(
    parties: dict[str, Any], booking: Booking, clock: Any, video: FakeVideo
) -> None:
    client = as_party(parties, "client")
    url = f"/api/v1/sessions/{booking.id}/join/"
    clock(at(slot_day(), 9, 45))
    res = client.post(url)
    assert res.status_code == 409 and "10 minutes before" in res.json()["detail"]
    clock(at(slot_day(), 9, 51))
    assert client.get(f"/api/v1/sessions/{booking.id}/").json()["state"] == "open"
    assert client.post(url).status_code == 200
    clock(at(slot_day(), 11, 1))  # ended 10:50, closed 11:00
    assert client.post(url).status_code == 409


def test_video_join_gives_role_token_and_no_personal_data(
    parties: dict[str, Any], booking: Booking, clock: Any, video: FakeVideo
) -> None:
    open_now(clock)
    client_res = as_party(parties, "client").post(f"/api/v1/sessions/{booking.id}/join/").json()
    doctor_res = as_party(parties, "doctor").post(f"/api/v1/sessions/{booking.id}/join/").json()
    assert video.rooms == [f"mc-{booking.id.hex}"]  # one room per booking, named by ID only
    assert client_res["video"]["room_id"] == doctor_res["video"]["room_id"]
    assert client_res["video"]["display_name"] == "Client"
    assert doctor_res["video"]["display_name"] == "Doctor"
    roles = [t["role"] for t in video.tokens]
    assert roles == ["client", "doctor"]
    sent = json.dumps(video.tokens + [{"rooms": video.rooms}])
    for private in (
        parties["client"].full_name,
        parties["client"].email,
        str(parties["client"].id),
        parties["doctor"].user.full_name,
        str(parties["doctor"].user.id),
    ):
        assert private not in sent
    # Token lifetime ends when the session closes (11:00), 55 minutes from 10:05.
    assert all(t["expires_in"] == 55 * 60 for t in video.tokens)
    session = Session.objects.get(booking=booking)
    assert session.both_joined


def test_chat_session_join_has_no_video(
    parties: dict[str, Any], clock: Any, video: FakeVideo
) -> None:
    chat_booking = make_booking(parties, kind="chat")
    open_now(clock)
    res = as_party(parties, "client").post(f"/api/v1/sessions/{chat_booking.id}/join/").json()
    assert res["video"] is None and video.rooms == []


def test_cancelled_booking_cannot_be_joined(
    parties: dict[str, Any], clock: Any, video: FakeVideo
) -> None:
    cancelled = make_booking(parties, status=BookingStatus.CANCELLED_CLIENT)
    open_now(clock)
    assert (
        as_party(parties, "client").post(f"/api/v1/sessions/{cancelled.id}/join/").status_code
        == 409
    )


def test_video_outage_is_a_friendly_503(
    parties: dict[str, Any], booking: Booking, clock: Any, monkeypatch: Any
) -> None:
    from apps.consultations.video import VideoError

    class Down:
        def create_room(self, name: str) -> str:
            raise VideoError("down")

    monkeypatch.setattr("apps.consultations.video.get_video_gateway", lambda: Down())
    open_now(clock)
    res = as_party(parties, "client").post(f"/api/v1/sessions/{booking.id}/join/")
    assert res.status_code == 503 and "try again" in res.json()["detail"]


def test_real_gateway_signs_a_valid_100ms_token(settings: Any) -> None:
    import hashlib
    import hmac as _hmac

    from apps.consultations.video import HundredMsGateway

    settings.HMS_ACCESS_KEY = "access-key"
    settings.HMS_APP_SECRET = "app-secret"
    settings.HMS_TEMPLATE_ID = "template"
    token = HundredMsGateway().auth_token(
        room_id="room1", role="client", peer_id="abc", expires_in=600
    )
    header, payload, signature = token.split(".")
    expected = _hmac.new(b"app-secret", f"{header}.{payload}".encode(), hashlib.sha256).digest()
    assert base64.urlsafe_b64decode(signature + "==") == expected
    claims = json.loads(base64.urlsafe_b64decode(payload + "=="))
    assert claims["room_id"] == "room1" and claims["role"] == "client"
    assert claims["type"] == "app" and claims["access_key"] == "access-key"
    assert claims["exp"] - claims["iat"] == 600


# --- Completion when both joined ---------------------------------------------------------


def test_both_joined_completes_at_end(
    parties: dict[str, Any], booking: Booking, clock: Any, video: FakeVideo, gateway: Any
) -> None:
    open_now(clock)
    as_party(parties, "client").post(f"/api/v1/sessions/{booking.id}/join/")
    as_party(parties, "doctor").post(f"/api/v1/sessions/{booking.id}/join/")
    clock(at(slot_day(), 10, 45))
    call_command("complete_past_bookings")
    assert Booking.objects.get(pk=booking.id).status == BookingStatus.CONFIRMED  # not over
    clock(at(slot_day(), 10, 51))
    call_command("complete_past_bookings")
    assert Booking.objects.get(pk=booking.id).status == BookingStatus.COMPLETED
    assert AuditLog.objects.filter(action="booking.auto_complete_joined").exists()


def test_only_one_joined_waits_for_the_doctor(
    parties: dict[str, Any], booking: Booking, clock: Any, video: FakeVideo, gateway: Any
) -> None:
    open_now(clock)
    as_party(parties, "doctor").post(f"/api/v1/sessions/{booking.id}/join/")
    clock(at(slot_day(), 11))
    call_command("complete_past_bookings")
    assert Booking.objects.get(pk=booking.id).status == BookingStatus.CONFIRMED


# --- Chat ---------------------------------------------------------------------------------


def test_chat_only_while_open_history_after(
    parties: dict[str, Any], booking: Booking, clock: Any
) -> None:
    client = as_party(parties, "client")
    doc = as_party(parties, "doctor")
    url = f"/api/v1/sessions/{booking.id}/messages/"
    clock(at(slot_day(), 9, 30))
    assert client.post(url, {"body": "early"}, format="json").status_code == 409
    open_now(clock)
    assert client.post(url, {"body": SECRET_CHAT}, format="json").status_code == 201
    assert doc.post(url, {"body": "Thank you for sharing"}, format="json").status_code == 201
    clock(at(slot_day(), 12))
    assert client.post(url, {"body": "late"}, format="json").status_code == 409
    history = doc.get(url).json()
    assert [(m["sender"], m["body"]) for m in history] == [
        ("client", SECRET_CHAT),
        ("doctor", "Thank you for sharing"),
    ]
    assert client.get(url).json() == history
    for m in ChatMessage.objects.all():
        assert SECRET_CHAT not in m.body


def test_chat_is_private_to_the_booking(
    parties: dict[str, Any], booking: Booking, clock: Any, as_role: Any
) -> None:
    open_now(clock)
    as_party(parties, "client").post(
        f"/api/v1/sessions/{booking.id}/messages/", {"body": SECRET_CHAT}, format="json"
    )
    stranger, _ = as_role(Role.CLIENT)
    other_doctor, _ = as_role(Role.DOCTOR)
    for who in (stranger, other_doctor):
        assert who.get(f"/api/v1/sessions/{booking.id}/messages/").status_code == 404
        assert (
            who.post(
                f"/api/v1/sessions/{booking.id}/messages/", {"body": "hi"}, format="json"
            ).status_code
            == 404
        )


def test_chat_message_length_limit(parties: dict[str, Any], booking: Booking, clock: Any) -> None:
    open_now(clock)
    res = as_party(parties, "client").post(
        f"/api/v1/sessions/{booking.id}/messages/", {"body": "x" * 4001}, format="json"
    )
    assert res.status_code == 400


# --- WebSocket ----------------------------------------------------------------------------


def _socket(
    booking: Booking, api_client: APIClient | None, origin: str = "http://testserver"
) -> WebsocketCommunicator:
    from config.asgi import application

    headers = [(b"origin", origin.encode())]
    if api_client is not None:
        headers.append((b"cookie", f"sessionid={api_client.cookies['sessionid'].value}".encode()))
    return WebsocketCommunicator(application, f"/api/v1/ws/sessions/{booking.id}/", headers=headers)


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_websocket_delivers_messages_to_both_parties(
    parties: dict[str, Any], booking: Booking, clock: Any
) -> None:
    open_now(clock)
    client = as_party(parties, "client")
    doc = as_party(parties, "doctor")

    async def conversation() -> list[dict[str, Any]]:
        client_ws = _socket(booking, client)
        doctor_ws = _socket(booking, doc)
        assert (await client_ws.connect())[0]
        assert (await doctor_ws.connect())[0]
        await sync_to_async(client.post)(
            f"/api/v1/sessions/{booking.id}/messages/", {"body": SECRET_CHAT}, format="json"
        )
        events = [await ws.receive_json_from(timeout=3) for ws in (client_ws, doctor_ws)]
        for ws in (client_ws, doctor_ws):
            await ws.disconnect()
        return events

    for event in async_to_sync(conversation)():
        assert event["type"] == "message"
        assert event["message"]["body"] == SECRET_CHAT
        assert event["message"]["sender"] == "client"


@pytest.mark.django_db(transaction=True, serialized_rollback=True)
def test_websocket_refuses_outsiders(
    parties: dict[str, Any], booking: Booking, clock: Any, make_user: Any
) -> None:
    open_now(clock)
    stranger = login(APIClient(), make_user(Role.CLIENT))
    admin = login(APIClient(), make_user(Role.ADMIN))
    doctor_without_mfa = login(APIClient(), parties["doctor"].user, verified=False)
    for api_client in (None, stranger, admin, doctor_without_mfa):
        ws = _socket(booking, api_client)
        connected, _ = async_to_sync(ws.connect)()
        assert not connected
    # Right person, wrong site.
    ws = _socket(booking, as_party(parties, "client"), origin="https://evil.example")
    connected, _ = async_to_sync(ws.connect)()
    assert not connected
