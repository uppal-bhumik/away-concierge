# Away Concierge

**A WhatsApp travel concierge that understands how Indians actually text.**
Send it *"Delhi se Dubai 20 Jan, 2 log, 40k budget"* and it works out the trip, asks only for
what's missing, and replies with the three best flight options, including fares quoted by
offline travel agents.

**▶ [Watch the 2-minute demo on Loom](https://www.loom.com/share/44f41f903cd94551ab44f25d246f7cf7)**

<img src="docs/demo-whatsapp.png" alt="Real WhatsApp conversation with the concierge" width="720">

*A real conversation on a phone: Hinglish in, a follow-up question, then ranked options.*

---

## What it does

```
You:  Delhi se Dubai 20 Jan, 2 log, 40k budget
Bot:  Got it: Delhi → Dubai · 20 Jan · 2 travellers · budget ₹40,000
      To find flights I need a few more details:
       • One-way or return?
You:  return, 25 Jan
Bot:  ✈️ Delhi → Dubai · 20 Jan → 25 Jan · 2 travellers · budget ₹40,000
      Nothing fits your ₹40,000 budget 😕 Closest options:
      1. ₹49,200 total for 2
         Go:   SpiceJet SG 11 · 20 Jan 17:30 → 19:55 · direct · 🤝 agent quote
         Back: flydubai FZ 433 · 25 Jan 03:50 → 08:40 · direct · 🤝 agent quote
      ...
You:  budget 60k
Bot:  (same trip, new budget, searched again. No starting over.)
```

- **Hinglish and shorthand:** "2 log", "40k", "1.5 lakh", per-person budgets, dates without a year.
- **Asks, never guesses:** if a detail is missing (one-way or return? which date?) it asks for
  exactly that, and nothing else.
- **Remembers the conversation:** "return, 25 Jan" fills the gap in the trip it already knows;
  "budget 60k" changes one field and searches again.
- **Honest about budgets:** if nothing fits, it says so and shows the closest options.
- **Ranks like a traveller would:** price plus a penalty per stop, so a cheap 6 a.m. one-stop
  flight doesn't beat a direct one by a few hundred rupees. The cheapest is still tagged 💰.
- **Agent quotes:** 🤝 marks fares from offline agents, shown next to online fares.

## How it works

```mermaid
flowchart LR
    U[WhatsApp user] -->|message| P[Provider<br/>Meta / Twilio / Vonage]
    P -->|webhook| A[Adapter<br/>app/whatsapp/]
    A --> H["handle_message()<br/>app/agent/conversation.py"]
    H --> X[LLM extractor<br/>→ TripRequest]
    X -->|validated by Pydantic| H
    H --> S[Flight search<br/>app/flights/]
    S --> R[Reply templates<br/>app/agent/replies.py]
    R --> A
    A -->|send API| P
```

### Design decisions

| Decision | Why |
|---|---|
| **The LLM only extracts; templates write the reply** | Every price and flight number comes from search results, never from the model. It can't invent a fare. |
| **Pydantic `TripRequest` is the contract** | LLM output is validated (IATA codes, dates, 1–9 travellers, return after departure). Invalid output is sent back to the model with the exact error, once. |
| **Merging happens in code, not in the prompt** | The model sees what's already known, but new values are merged in Python, so a short reply can never erase what the user said earlier. |
| **One brain, many channels (adapter pattern)** | `handle_message(user_id, text, store)` knows nothing about WhatsApp. Meta Cloud API, Twilio and Vonage are thin adapters around it. Adding Telegram or a web chat is one file. |
| **Webhooks answer 200 at once, then think** | LLM calls take seconds; providers retry slow webhooks. Replies are sent from a background task. |
| **Idempotent and verified** | Duplicate deliveries are dropped by message id. Meta (`X-Hub-Signature-256`) and Twilio signatures are checked in constant time. |
| **Provider-agnostic LLM** | OpenAI SDK pointed at any OpenAI-compatible endpoint. The demo runs on Gemini; switching model or provider is a `.env` change. |

## Project layout

```
app/
  models.py          Pydantic contract: TripRequest, Flight, TripOption
  config.py          settings from .env
  store.py           per-user conversation state (in memory)
  agent/
    prompts.py       extraction prompt (Hinglish, lakh/k, per-person budgets)
    extractor.py     LLM call → validated TripRequest, with a self-correcting retry
    conversation.py  handle_message(): the single entry point for every channel
    replies.py       reply templates (Indian number format, ₹)
  flights/
    mock_flights.json  daily schedule: 35 flights on 12 routes, returns included
    search.py          date filtering, budget check, ranking
  whatsapp/
    webhook.py, client.py                  Meta WhatsApp Cloud API
    twilio_webhook.py, twilio_client.py    Twilio WhatsApp
    vonage_webhook.py, vonage_client.py    Vonage Messages API
  main.py            FastAPI app wiring the routes
cli.py               chat with the bot in your terminal, no WhatsApp needed
tests/               68 offline tests + 6 live LLM tests
```

## Run it

**1. Install** (Python 3.11+)

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # Windows: copy .env.example .env
```

Put an LLM key in `.env`. A free [Google AI Studio](https://aistudio.google.com) key works with
the defaults in `.env.example`. Check it with `python tests/check_openai.py`.

**2. Chat in the terminal** (no WhatsApp needed)

```bash
python cli.py
```

**3. Run the tests**

```bash
python -m pytest -k "not live"     # offline, no API calls
python -m pytest                   # also runs the live LLM tests
```

**4. Connect WhatsApp** (any one provider)

```bash
uvicorn app.main:app --port 8000
cloudflared tunnel --url http://localhost:8000    # gives you a public https URL
```

| Provider | Webhook URL to set | `.env` keys |
|---|---|---|
| Vonage Messages API Sandbox (used in the demo) | `/vonage/inbound` and `/vonage/status` | `VONAGE_API_KEY`, `VONAGE_API_SECRET` |
| Meta WhatsApp Cloud API | `/webhook` | `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `WHATSAPP_VERIFY_TOKEN`, `WHATSAPP_APP_SECRET` |
| Twilio WhatsApp | `/twilio/webhook` | `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN` |

## Prototype limits, and what comes next

This is a working prototype, not production. Honest limits:

- **Flights are mock data:** a realistic daily schedule from Delhi, Mumbai and Bengaluru to
  Dubai, Bangkok, Singapore and London. The search interface (`TripRequest` in,
  ranked `TripOption`s out) is where real quotes would plug in.
- **Conversation state is in memory:** it resets when the server restarts. Redis would be the
  next step.
- **Text only:** images and voice notes get a polite "please type it" reply.

Next steps I'd build:
1. Replace the mock schedule with live online fares and quotes collected from offline agents.
2. Let the traveller pick an option and hand it to the negotiation flow ("Option 2, but can you
   get it under ₹45k?").
3. WhatsApp reply buttons and list messages for choosing options, plus voice-note transcription.
4. Persistent state, per-user preferences (home airport, airline), and price-drop alerts.

---

Built by **Bhumik Uppal**, Founder's Office SDE at a small startup in Delhi.

**🌐 Portfolio: [bhumik.tech](https://bhumik.tech)**
