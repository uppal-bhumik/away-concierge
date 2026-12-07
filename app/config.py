"""Reads API keys and settings from .env. (Step 2)

pydantic-settings matches each field to an environment variable of the same name
(case-insensitive), e.g. `openai_model` <- OPENAI_MODEL. Missing required values
fail loudly at startup instead of halfway through a conversation.
"""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root, so .env is found no matter which folder you run from
ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", extra="ignore")

    # LLM: any OpenAI-compatible provider (currently Gemini's free tier)
    openai_api_key: str
    openai_base_url: str | None = None  # None means OpenAI itself
    openai_model: str = "gemini-3.5-flash-lite"

    # WhatsApp Cloud API (Step 5). Optional, so cli.py works without them.
    whatsapp_token: str | None = None  # access token from Meta's API Setup page
    whatsapp_phone_number_id: str | None = None  # the test number's ID (not the number)
    whatsapp_verify_token: str | None = None  # any secret string you choose
    whatsapp_app_secret: str | None = None  # App settings -> Basic; used to check signatures
    whatsapp_api_version: str = "v23.0"

    # Twilio WhatsApp (backup channel). All optional.
    # SID + auth token: send replies through Twilio's API (needed for the new trial
    #   "Try out WhatsApp" panel, which ignores TwiML replies).
    # Auth token + webhook URL: incoming requests must carry a valid X-Twilio-Signature.
    twilio_account_sid: str | None = None  # Twilio Console Home -> Account SID (starts "AC")
    twilio_auth_token: str | None = None  # Twilio Console Home -> Auth Token
    twilio_webhook_url: str | None = None  # the exact public URL given to Twilio

    # Vonage Messages API Sandbox (free WhatsApp sandbox, 100 messages/month)
    vonage_api_key: str | None = None  # Dashboard -> API Settings (like a username)
    vonage_api_secret: str | None = None  # Dashboard -> API Settings (like a password)
    vonage_messages_url: str = "https://messages-sandbox.nexmo.com/v1/messages"


@lru_cache  # read .env once, then reuse the same object
def get_settings() -> Settings:
    return Settings()
