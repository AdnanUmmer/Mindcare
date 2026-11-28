"""Delivery: email over plain SMTP, SMS through MSG91 DLT templates.

The email provider is a setting (EMAIL_HOST and friends), not code: Gmail or Google
Workspace now, ZeptoMail or Amazon SES later. SMS needs a DLT-approved template per
message kind (MSG91_TEMPLATES); a kind without one simply isn't sent by SMS.
"""

from __future__ import annotations

import json
import urllib.request

from django.conf import settings
from django.core.mail import EmailMessage

from core.crypto import normalise_phone

from .messages import Message

MSG91_URL = "https://control.msg91.com/api/v5/flow"
TIMEOUT_SECONDS = 15


class DeliveryError(Exception):
    """The provider refused or couldn't be reached. Safe to retry."""


def email_enabled() -> bool:
    return bool(settings.NOTIFY_EMAIL_ENABLED)


def sms_template(kind: str) -> str:
    if not (settings.NOTIFY_SMS_ENABLED and settings.MSG91_AUTH_KEY):
        return ""
    return str(settings.MSG91_TEMPLATES.get(kind, ""))


def send_email(to: str, message: Message) -> None:
    EmailMessage(
        subject=message.subject,
        body=message.body,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[to],
    ).send(fail_silently=False)


def send_sms(phone: str, template_id: str, message: Message) -> None:
    mobile = normalise_phone(phone).lstrip("+")  # MSG91 wants 91XXXXXXXXXX
    payload = {
        "template_id": template_id,
        "short_url": "0",
        "recipients": [{"mobiles": mobile, **message.sms_vars}],
    }
    req = urllib.request.Request(  # noqa: S310 - fixed https MSG91 endpoint
        MSG91_URL,
        data=json.dumps(payload).encode(),
        headers={
            "authkey": settings.MSG91_AUTH_KEY,
            "accept": "application/json",
            "content-type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as res:  # noqa: S310
            body = json.loads(res.read() or b"{}")
    except (OSError, ValueError) as exc:
        raise DeliveryError(type(exc).__name__) from exc
    if body.get("type") == "error":
        raise DeliveryError("msg91_error")
