import asyncio
from enricher.browser import BrowserSession

async def main():
    urls = ["https://postman.com", "https://supabase.com", "https://vapi.ai",
            "https://supabase.com/this-page-does-not-exist",
            "https://nonexistent-xyz-123.com"]
    async with BrowserSession() as b:
        results = await asyncio.gather(*(b.fetch(u) for u in urls))
    for r in results:
        print(f"{r.url:55} ok={r.ok} status={r.status_code} len={len(r.html)} blocked={r.blocked} err={r.error}")
        print([r.permanent for r in results])
asyncio.run(main())
