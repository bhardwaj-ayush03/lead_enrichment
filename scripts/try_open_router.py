import asyncio
import os

from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()


async def main():
    key = os.getenv("OPENROUTER_API_KEY")
    model = os.getenv("OPENROUTER_MODEL", "google/gemma-4-31b-it:free")
    print("key loaded:", bool(key), "| model:", model)
    client = AsyncOpenAI(base_url="https://openrouter.ai/api/v1", api_key=key)
    try:
        r = await client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": 'Reply with this JSON: {"ok": true}'}],
            response_format={"type": "json_object"},
            max_tokens=50,
        )
        print("OK:", r.choices[0].message.content)
    except Exception as e:
        print(type(e).__name__, str(e)[:300])


asyncio.run(main())