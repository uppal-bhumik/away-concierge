"""Starts the FastAPI app and connects the routes. (Step 5)

Run:  uvicorn app.main:app --port 8000
Then expose it with a tunnel (cloudflared / ngrok) and give Meta https://<tunnel>/webhook
"""

import logging

from fastapi import FastAPI

from app.whatsapp.webhook import router as whatsapp_router

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

app = FastAPI(title="Away Concierge")
app.include_router(whatsapp_router)


@app.get("/")
def health() -> dict:
    """Quick check that the server (and the tunnel) is up."""
    return {"status": "ok", "service": "away-concierge"}
