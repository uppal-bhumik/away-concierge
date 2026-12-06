"""Quick check that the LLM API key works.

Run:  python tests/check_openai.py
Needs OPENAI_API_KEY in your .env file.

Works with OpenAI or any OpenAI-compatible provider (e.g. Gemini): set
OPENAI_BASE_URL in .env and the openai library sends requests there instead.
"""
import os
import sys

from dotenv import load_dotenv
from openai import APIConnectionError, APIStatusError, OpenAI

load_dotenv()  # reads .env into environment variables

# Override with OPENAI_MODEL in .env (e.g. a Gemini "flash" model)
MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")

# A hint for the common failures; the provider's own message is always printed too.
HINTS = {
    401: "Key rejected. Check OPENAI_API_KEY in .env (no quotes or spaces).",
    403: "Key not allowed to use this API or model.",
    404: f"Model '{MODEL}' not found. Check OPENAI_MODEL in .env.",
    429: "Rate limit hit or no credits/quota left.",
}


def main() -> None:
    if not os.getenv("OPENAI_API_KEY"):
        sys.exit("No OPENAI_API_KEY found. Add it to your .env file.")

    client = OpenAI()  # reads OPENAI_API_KEY and OPENAI_BASE_URL automatically
    print(f"Provider: {client.base_url}")
    print(f"Model:    {MODEL}")

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": "You are a friendly travel assistant. Reply in one short sentence."},
                {"role": "user", "content": "Delhi se Dubai jaana hai 20 Jan ko, 2 log."},
            ],
            # Generous limit: some models "think" first, and thinking uses tokens too.
            max_tokens=300,
        )
    except APIConnectionError:
        sys.exit("Could not reach the provider. Check OPENAI_BASE_URL and your internet.")
    except APIStatusError as e:
        hint = HINTS.get(e.status_code, "Request failed.")
        # Some providers (Gemini) wrap the error in a list, which the openai library
        # can't parse, so e.message is empty. Fall back to the raw response text.
        detail = e.response.text.strip()[:600] or e.message
        sys.exit(f"{hint}\nProvider said ({e.status_code}):\n{detail}")

    reply = response.choices[0].message.content
    usage = response.usage

    print("Key works!")
    print(f"Reply:    {reply or '(empty reply: try a higher max_tokens)'}")
    if usage:
        print(f"Tokens:   {usage.prompt_tokens} in, {usage.completion_tokens} out")


if __name__ == "__main__":
    main()
