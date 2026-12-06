"""Quick check that the OpenAI API key works.

Run:  python check_openai.py
Needs OPENAI_API_KEY in your .env file.
"""
import os
import sys

from dotenv import load_dotenv
from openai import OpenAI, AuthenticationError, NotFoundError, RateLimitError

load_dotenv()  # reads .env into environment variables

# Cheap model by default; override with OPENAI_MODEL in .env
MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-nano")


def main() -> None:
    if not os.getenv("OPENAI_API_KEY"):
        sys.exit("No OPENAI_API_KEY found. Add it to your .env file.")

    client = OpenAI()  # picks up OPENAI_API_KEY automatically

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=[
                {"role": "system", "content": "You are a friendly travel assistant. Reply in one short sentence."},
                {"role": "user", "content": "Delhi se Dubai jaana hai 20 Jan ko, 2 log."},
            ],
            max_tokens=60,
        )
    except AuthenticationError:
        sys.exit("Key rejected. Check OPENAI_API_KEY in .env (no quotes or spaces).")
    except NotFoundError:
        sys.exit(f"Model '{MODEL}' not available on your account. Set OPENAI_MODEL in .env.")
    except RateLimitError:
        sys.exit("Rate limit or no credits. Check billing at platform.openai.com.")

    reply = response.choices[0].message.content
    usage = response.usage

    print("Key works!")
    print(f"Model:  {response.model}")
    print(f"Reply:  {reply}")
    print(f"Tokens: {usage.prompt_tokens} in, {usage.completion_tokens} out")


if __name__ == "__main__":
    main()
