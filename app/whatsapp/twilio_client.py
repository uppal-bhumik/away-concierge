"""Sends WhatsApp replies through Twilio's REST API. (Step 5, backup)

Twilio's new trial "Try out WhatsApp" panel ignores TwiML returned by the webhook,
so replies go out as a separate API call, like Twilio's own auto-reply does.
Knows nothing about flights: it delivers a piece of text.
"""

import logging

import httpx

from app.config import get_settings

log = logging.getLogger(__name__)

MAX_BODY = 1600  # Twilio's limit for one WhatsApp message


class TwilioError(Exception):
    """Twilio refused to send the message."""


def can_send() -> bool:
    s = get_settings()
    return bool(s.twilio_account_sid and s.twilio_auth_token)


def send_whatsapp(from_: str, to: str, body: str) -> None:
    """Send a WhatsApp message. Addresses look like 'whatsapp:+919812345678'."""
    s = get_settings()
    if not can_send():
        raise TwilioError("TWILIO_ACCOUNT_SID and TWILIO_AUTH_TOKEN must be set in .env")

    response = httpx.post(
        f"https://api.twilio.com/2010-04-01/Accounts/{s.twilio_account_sid}/Messages.json",
        auth=(s.twilio_account_sid, s.twilio_auth_token),  # HTTP Basic auth
        data={"From": from_, "To": to, "Body": body[:MAX_BODY]},  # form fields, not JSON
        timeout=15,
    )
    if response.status_code not in (200, 201):
        # Twilio explains the problem in the body (bad credentials, number not joined, ...)
        raise TwilioError(f"{response.status_code}: {response.text[:500]}")
    log.info("Sent Twilio reply to %s", to)
