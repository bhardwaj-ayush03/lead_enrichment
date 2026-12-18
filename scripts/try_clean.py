from __future__ import annotations

import asyncio

from enricher.browser import BrowserSession
from enricher.cleaner import clean


async def main() -> None:
    """Inspect cleaned page sizes and contact signals."""
    async with BrowserSession() as b:
        # 1. homepages: size reduction and signals
        for domain in ["postman.com", "supabase.com", "vapi.ai"]:
            r = await b.fetch(f"https://{domain}")
            c = clean(r.final_url or r.url, r.html)
            print(
                f"\n{domain}: raw={c.raw_chars:,} chars -> clean={c.clean_chars:,} chars (~{c.approx_tokens:,} tokens)"
            )
            print("  title:", c.title)
            print("  emails:", c.emails)
            print("  linkedin company:", c.linkedin_company)
            print("  linkedin people:", c.linkedin_people)
            print("  ---\n" + c.markdown[:700])

        # 2. subpage: emails and founders should be found
        r = await b.fetch("https://www.postman.com/company/about-postman")
        c = clean(r.final_url or r.url, r.html)
        print("\n=== postman about page ===")
        print("emails:", c.emails)  # expect info@postman.com and info-jp@postman.com
        print(c.markdown[:800])  # expect the founders section


if __name__ == "__main__":
    asyncio.run(main())
