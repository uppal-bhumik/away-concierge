"""Tests for the Twilio WhatsApp adapter. (Step 5, backup) All offline.
Run: python -m pytest tests/test_twilio.py -v
"""

import base64
import hashlib
import hmac

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import app
from app.whatsapp import twilio_client, twilio_webhook
from app.whatsapp.webhook import NOT_TEXT_REPLY

URL = "https://demo.trycloudflare.com/twilio/webhook"
TOKEN = "test-auth-token"
BOT = "whatsapp:+17372508034"
USER = "whatsapp:+919812345678"

http = TestClient(app)


def make_settings(**overrides) -> Settings:
    values = dict(openai_api_key="x", twilio_account_sid=None,
                  twilio_auth_token=None, twilio_webhook_url=None)
    return Settings(_env_file=None, **{**values, **overrides})  # ignore the real .env


def use_settings(monkeypatch, **overrides):
    """Both Twilio modules read settings; give them the same fake ones."""
    fake = lambda: make_settings(**overrides)  # noqa: E731
    monkeypatch.setattr(twilio_webhook, "get_settings", fake)
    monkeypatch.setattr(twilio_client, "get_settings", fake)


def form(body="Delhi se Dubai", media="0") -> dict:
    """The main fields Twilio sends for an incoming WhatsApp message."""
    return {"From": USER, "To": BOT, "Body": body, "NumMedia": media,
            "MessageSid": "SM123", "ProfileName": "Bhumik"}


@pytest.fixture
def seen(monkeypatch):
    """Fake the bot brain; record (user_id, text) it was called with. TwiML mode."""
    calls = []

    def fake_handle(user_id, text, store):
        calls.append((user_id, text))
        return "Got it: Delhi → Dubai & more <details>"

    monkeypatch.setattr(twilio_webhook, "handle_message", fake_handle)
    use_settings(monkeypatch)
    return calls


@pytest.fixture
def outbox(seen, monkeypatch):
    """API mode: credentials set, sending faked; returns the list of sent messages."""
    sent = []
    use_settings(monkeypatch, twilio_account_sid="AC123", twilio_auth_token=TOKEN)
    monkeypatch.setattr(twilio_webhook, "send_whatsapp",
                        lambda from_, to, body: sent.append((from_, to, body)))
    return sent


# ---------- TwiML mode (no credentials) ----------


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


# ---------- API mode (credentials set) ----------


def test_api_mode_sends_reply_by_api(outbox):
    r = http.post("/twilio/webhook", data=form())
    assert r.status_code == 200
    assert r.text == twilio_webhook.EMPTY_TWIML  # nothing in the response itself
    assert outbox == [(BOT, USER, "Got it: Delhi → Dubai & more <details>")]


def test_api_mode_send_failure_does_not_crash(seen, monkeypatch):
    use_settings(monkeypatch, twilio_account_sid="AC123", twilio_auth_token=TOKEN)

    def boom(from_, to, body):
        raise twilio_client.TwilioError("401: bad credentials")

    monkeypatch.setattr(twilio_webhook, "send_whatsapp", boom)
    assert http.post("/twilio/webhook", data=form()).status_code == 200


def test_send_whatsapp_calls_twilio_api(monkeypatch):
    calls = []

    class FakeResponse:
        status_code = 201
        text = "{}"

    def fake_post(url, auth, data, timeout):
        calls.append((url, auth, data))
        return FakeResponse()

    use_settings(monkeypatch, twilio_account_sid="AC123", twilio_auth_token=TOKEN)
    monkeypatch.setattr(twilio_client.httpx, "post", fake_post)
    twilio_client.send_whatsapp(from_=BOT, to=USER, body="hello")

    url, auth, data = calls[0]
    assert url == "https://api.twilio.com/2010-04-01/Accounts/AC123/Messages.json"
    assert auth == ("AC123", TOKEN)
    assert data == {"From": BOT, "To": USER, "Body": "hello"}


def test_send_whatsapp_needs_credentials(monkeypatch):
    use_settings(monkeypatch)
    with pytest.raises(twilio_client.TwilioError):
        twilio_client.send_whatsapp(from_=BOT, to=USER, body="hello")


# ---------- signature check ----------


def sign(fields: dict, token: str) -> str:
    data = URL + "".join(k + v for k, v in sorted(fields.items()))
    return base64.b64encode(hmac.new(token.encode(), data.encode(), hashlib.sha1).digest()).decode()


def test_valid_signature_is_accepted(seen, monkeypatch):
    use_settings(monkeypatch, twilio_auth_token=TOKEN, twilio_webhook_url=URL)
    fields = form()
    r = http.post("/twilio/webhook", data=fields, headers={"X-Twilio-Signature": sign(fields, TOKEN)})
    assert r.status_code == 200 and len(seen) == 1


def test_forged_signature_is_rejected(seen, monkeypatch):
    use_settings(monkeypatch, twilio_auth_token=TOKEN, twilio_webhook_url=URL)
    fields = form()
    r = http.post("/twilio/webhook", data=fields, headers={"X-Twilio-Signature": sign(fields, "wrong")})
    assert r.status_code == 401 and seen == []
