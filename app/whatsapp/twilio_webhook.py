"""WhatsApp via the Twilio Sandbox: a second adapter for the same bot. (Step 5, backup)

Same brain as the Meta webhook, different envelope:
- Twilio POSTs form fields (From, Body, NumMedia, ...) instead of JSON
- we reply by RETURNING TwiML (a small XML document) in the HTTP response,
  so no API call and no sending token are needed

    Twilio form  ->  plain text  ->  handle_message()  ->  plain text  ->  TwiML
"""

import base64
import hashlib
import hmac
import logging
from urllib.parse import parse_qsl
from xml.sax.saxutils import escape

from fastapi import APIRouter, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from app.agent.conversation import handle_message
from app.config import get_settings
from app.store import ConversationStore
from app.whatsapp.webhook import NOT_TEXT_REPLY

log = logging.getLogger(__name__)
router = APIRouter()
store = ConversationStore()

MAX_BODY = 1600  # Twilio's limit for one WhatsApp message


@router.post("/twilio/webhook")
async def receive(request: Request) -> Response:
    raw = (await request.body()).decode()
    form = dict(parse_qsl(raw, keep_blank_values=True))
    check_signature(form, request.headers.get("X-Twilio-Signature"))

    sender = phone_number(form.get("From", ""))  # "whatsapp:+9198..." -> "9198..."
    text = form.get("Body", "").strip()
    log.info("Twilio from %s: %r", sender, text)

    if not text:  # photo, voice note, sticker...
        reply = NOT_TEXT_REPLY
    else:
        # handle_message is ordinary blocking code (it waits for the LLM), so run it
        # in a worker thread instead of freezing the server for everyone else.
        reply = await run_in_threadpool(handle_message, sender, text, store)

    return Response(content=twiml(reply), media_type="application/xml")


def phone_number(twilio_address: str) -> str:
    """Twilio writes numbers as 'whatsapp:+919812345678'; keep the digits, like Meta does."""
    return twilio_address.removeprefix("whatsapp:").removeprefix("+")


def twiml(text: str) -> str:
    """Wrap a reply in TwiML. escape() turns & < > into XML-safe text."""
    return f'<?xml version="1.0" encoding="UTF-8"?><Response><Message>{escape(text[:MAX_BODY])}</Message></Response>'


def check_signature(form: dict[str, str], header: str | None) -> None:
    """Reject requests not signed by Twilio with our auth token.

    Twilio signs: the exact public URL + every form field name and value, sorted by
    name, with HMAC-SHA1. Skipped unless TWILIO_AUTH_TOKEN and TWILIO_WEBHOOK_URL are set.
    """
    s = get_settings()
    if not (s.twilio_auth_token and s.twilio_webhook_url):
        return
    data = s.twilio_webhook_url + "".join(k + v for k, v in sorted(form.items()))
    digest = hmac.new(s.twilio_auth_token.encode(), data.encode(), hashlib.sha1).digest()
    expected = base64.b64encode(digest).decode()
    if not header or not hmac.compare_digest(header, expected):
        raise HTTPException(status_code=401, detail="Bad Twilio signature")
