"""WhatsApp via Twilio: a second adapter for the same bot. (Step 5, backup)

Same brain as the Meta webhook, different envelope. Twilio POSTs form fields
(From, To, Body, NumMedia, ...) instead of JSON. Two ways to reply:

1. API (used when TWILIO_ACCOUNT_SID + TWILIO_AUTH_TOKEN are set):
   answer 200 at once, then think and send the reply with Twilio's REST API in a
   background task. Needed for Twilio's new trial panel, which ignores TwiML.
2. TwiML (fallback): return the reply as a small XML document in the response.
   Works with Twilio's classic WhatsApp Sandbox, no credentials needed.

    Twilio form  ->  plain text  ->  handle_message()  ->  plain text  ->  API call / TwiML
"""

import base64
import hashlib
import hmac
import logging
from urllib.parse import parse_qsl
from xml.sax.saxutils import escape

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, Response
from starlette.concurrency import run_in_threadpool

from app.agent.conversation import handle_message
from app.config import get_settings
from app.store import ConversationStore
from app.whatsapp.twilio_client import MAX_BODY, TwilioError, can_send, send_whatsapp
from app.whatsapp.webhook import NOT_TEXT_REPLY

log = logging.getLogger(__name__)
router = APIRouter()
store = ConversationStore()

EMPTY_TWIML = '<?xml version="1.0" encoding="UTF-8"?><Response></Response>'


@router.post("/twilio/webhook")
async def receive(request: Request, background: BackgroundTasks) -> Response:
    raw = (await request.body()).decode()
    form = dict(parse_qsl(raw, keep_blank_values=True))
    check_signature(form, request.headers.get("X-Twilio-Signature"))

    user_address = form.get("From", "")  # the traveller, "whatsapp:+9198..."
    bot_address = form.get("To", "")  # our Twilio number, "whatsapp:+1737..."
    text = form.get("Body", "").strip()
    log.info("Twilio from %s: %r", phone_number(user_address), text)

    if can_send():
        # Way 1: quick 200 now, reply by API afterwards
        background.add_task(reply_by_api, user_address, bot_address, text)
        return Response(content=EMPTY_TWIML, media_type="application/xml")

    # Way 2: think now and put the reply in the response.
    # handle_message is ordinary blocking code (it waits for the LLM), so run it
    # in a worker thread instead of freezing the server for everyone else.
    reply = await run_in_threadpool(make_reply, phone_number(user_address), text)
    return Response(content=twiml(reply), media_type="application/xml")


def make_reply(user_id: str, text: str) -> str:
    if not text:  # photo, voice note, sticker...
        return NOT_TEXT_REPLY
    return handle_message(user_id, text, store)


def reply_by_api(user_address: str, bot_address: str, text: str) -> None:
    """Runs after the 200 has been sent: think, then send the reply through Twilio's API."""
    reply = make_reply(phone_number(user_address), text)
    try:
        send_whatsapp(from_=bot_address, to=user_address, body=reply)
    except TwilioError as e:
        log.error("Could not send Twilio reply to %s: %s", user_address, e)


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
