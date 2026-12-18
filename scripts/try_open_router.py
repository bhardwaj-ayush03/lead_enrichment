import asyncio
import os

from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()


async def main():
    client = AsyncOpenAI(
        base_url="https://openrouter.ai/api/v1",
        api_key=os.getenv("OPENROUTER_API_KEY"),
    )
    r = await client.chat.completions.create(
        model=os.getenv("OPENROUTER_MODEL", "google/gemma-4-31b-it:free"),
        messages=[{"role": "user", "content": "In one sentence, what is Postman?"}],
        max_tokens=60,
    )
    print(r.choices[0].message.content)


asyncio.run(main())