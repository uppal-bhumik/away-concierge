"""Tests for the Twilio WhatsApp Sandbox adapter. (Step 5, backup) All offline.
Run: python -m pytest tests/test_twilio.py -v
"""

import base64
import hashlib
import hmac

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app.whatsapp import twilio_webhook
from app.whatsapp.webhook import NOT_TEXT_REPLY

URL = "https://demo.trycloudflare.com/twilio/webhook"
TOKEN = "test-auth-token"

http = TestClient(app)


def make_settings(**overrides) -> Settings:
    values = dict(openai_api_key="x", twilio_auth_token=None, twilio_webhook_url=None)
    return Settings(_env_file=None, **{**values, **overrides})


def form(body="Delhi se Dubai", sender="whatsapp:+919812345678", media="0") -> dict:
    """The main fields Twilio sends for an incoming WhatsApp message."""
    return {"From": sender, "To": "whatsapp:+14155238886", "Body": body,
            "NumMedia": media, "MessageSid": "SM123", "ProfileName": "Bhumik"}


@pytest.fixture
def seen(monkeypatch):
    """Fake the bot brain; record (user_id, text) it was called with."""
    calls = []

    def fake_handle(user_id, text, store):
        calls.append((user_id, text))
        return "Got it: Delhi → Dubai & more <details>"

    monkeypatch.setattr(twilio_webhook, "handle_message", fake_handle)
    monkeypatch.setattr(twilio_webhook, "get_settings", make_settings)
    return calls


def test_reply_is_returned_as_twiml(seen):
    r = http.post("/twilio/webhook", data=form())
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/xml")
    assert "<Response><Message>" in r.text
    assert seen == [("919812345678", "Delhi se Dubai")]  # same id format as Meta


def test_special_characters_are_escaped(seen):
    r = http.post("/twilio/webhook", data=form())
    assert "&amp; more &lt;details&gt;" in r.text  # otherwise the XML would break


def test_photo_without_text_gets_polite_reply(seen):
    r = http.post("/twilio/webhook", data=form(body="", media="1"))
    assert NOT_TEXT_REPLY in r.text
    assert seen == []


def sign(fields: dict, token: str) -> str:
    data = URL + "".join(k + v for k, v in sorted(fields.items()))
    return base64.b64encode(hmac.new(token.encode(), data.encode(), hashlib.sha1).digest()).decode()


def test_valid_signature_is_accepted(seen, monkeypatch):
    monkeypatch.setattr(twilio_webhook, "get_settings",
                        lambda: make_settings(twilio_auth_token=TOKEN, twilio_webhook_url=URL))
    fields = form()
    r = http.post("/twilio/webhook", data=fields, headers={"X-Twilio-Signature": sign(fields, TOKEN)})
    assert r.status_code == 200 and len(seen) == 1


def test_forged_signature_is_rejected(seen, monkeypatch):
    monkeypatch.setattr(twilio_webhook, "get_settings",
                        lambda: make_settings(twilio_auth_token=TOKEN, twilio_webhook_url=URL))
    fields = form()
    r = http.post("/twilio/webhook", data=fields, headers={"X-Twilio-Signature": sign(fields, "wrong")})
    assert r.status_code == 401 and seen == []
