from __future__ import annotations

import asyncio
import os

from dotenv import load_dotenv
from openai import AsyncOpenAI

load_dotenv()


async def main() -> None:
    """Check the configured NVIDIA model directly."""
    client = AsyncOpenAI(
        base_url="https://integrate.api.nvidia.com/v1",
        api_key=os.getenv("NVIDIA_API_KEY"),
    )
    r = await client.chat.completions.create(
        model=os.getenv("NVIDIA_MODEL") or "nvidia/nemotron-3.5-lightning-30b-a3b",
        messages=[{"role": "user", "content": "In one sentence, what is Postman?"}],
        max_tokens=60,
    )
    print(r.choices[0].message.content)


if __name__ == "__main__":
    asyncio.run(main())
