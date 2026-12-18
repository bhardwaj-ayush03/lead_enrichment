import asyncio
from enricher.browser import BrowserSession
from enricher.discovery import discover

async def main():
    async with BrowserSession() as b:
        for domain in ["postman.com", "supabase.com", "vapi.ai"]:
            home = await b.fetch(f"https://{domain}")
            print(f"\n{domain}: {len(home.html)} chars")
            urls = discover(home.final_url or home.url, home.html)
            pages = await asyncio.gather(*(b.fetch(u) for u in urls))
            for p in pages:
                print("  ", p.status_code, p.url, "->", p.final_url, "|", p.ok)

asyncio.run(main())