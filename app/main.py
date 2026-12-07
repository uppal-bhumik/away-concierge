"""Starts the FastAPI app and connects the routes. (Step 5)

Run:  uvicorn app.main:app --port 8000
Then expose it with a tunnel (cloudflared / ngrok) and give the provider its URL:
  Meta:   https://<tunnel>/webhook
  Twilio: https://<tunnel>/twilio/webhook
  Vonage: https://<tunnel>/vonage/inbound  (and /vonage/status)
"""

import logging

from fastapi import FastAPI

from app.whatsapp.twilio_webhook import router as twilio_router
from app.whatsapp.vonage_webhook import router as vonage_router
from app.whatsapp.webhook import router as whatsapp_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="Away Concierge")
app.include_router(whatsapp_router)  # Meta Cloud API:  /webhook
app.include_router(twilio_router)  # Twilio Sandbox:    /twilio/webhook
app.include_router(vonage_router)  # Vonage Sandbox:    /vonage/inbound, /vonage/status


@app.get("/")
def health() -> dict:
    """Quick check that the server (and the tunnel) is up."""
    return {"status": "ok", "service": "away-concierge"}
