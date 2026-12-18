from __future__ import annotations

import asyncio

from enricher.browser import BrowserSession
from enricher.cleaner import clean
from enricher.extractor import extract


async def main() -> None:
    """Try structured extraction on two Postman pages."""
    async with BrowserSession() as b:
        urls = ["https://postman.com", "https://www.postman.com/company/about-postman"]
        results = await asyncio.gather(*(b.fetch(u) for u in urls))
        pages = [clean(r.final_url or r.url, r.html) for r in results if r.ok]

    data, usage, errors = await extract("postman.com", pages)
    print(data.model_dump_json(indent=2) if data else "FAILED")
    print("usage:", usage)
    print("errors:", errors)


if __name__ == "__main__":
    asyncio.run(main())
