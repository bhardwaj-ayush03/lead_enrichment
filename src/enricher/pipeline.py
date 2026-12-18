from __future__ import annotations

import asyncio
import logging
from .search import add_linkedin, find_leaders, search_enabled
from .schema import Usage
from .browser import BrowserSession
from .cleaner import clean
from .discovery import discover
from .extractor import extract
from .schema import DomainResult, LLMExtraction, Status

log = logging.getLogger(__name__)


def normalize_domain(raw: str) -> str:
    d = raw.strip().lower().removeprefix("https://").removeprefix("http://")
    return d.split("/")[0]


def blend_confidence(data: LLMExtraction, pages_ok: int, pages_total: int) -> float:
    """40% model's own estimate, 30% pages fetched, 30% fields actually filled."""
    fields = [
        bool(data.overview),
        bool(data.icp),
        bool(data.contacts),
        bool(data.team),
        any(m.linkedin_url for m in data.team),
    ]
    completeness = sum(fields) / len(fields)
    fetched = pages_ok / pages_total if pages_total else 0.0
    return round(0.4 * data.confidence + 0.3 * fetched + 0.3 * completeness, 2)

def _add_usage(a: Usage, b: Usage) -> Usage:
    return Usage(
        prompt_tokens=a.prompt_tokens + b.prompt_tokens,
        completion_tokens=a.completion_tokens + b.completion_tokens,
        estimated_cost_usd=round(a.estimated_cost_usd + b.estimated_cost_usd, 6),
    )

async def process_domain(domain: str, session: BrowserSession, max_pages: int = 5) -> DomainResult:
    """Full pipeline for one domain. Never raises: every failure ends up in result.errors."""
    domain = normalize_domain(domain)
    result = DomainResult(domain=domain, status=Status.FAILED)
    try:
        home = await session.fetch(f"https://{domain}")
        if not home.ok:
            result.errors.append(f"homepage: {home.error}")
            return result

        fetched = [home]
        seen = {home.final_url or home.url}
        urls = discover(home.final_url or home.url, home.html, max_pages=max_pages)
        subs = await asyncio.gather(*(session.fetch(u) for u in urls))
        attempted = 1 + len(subs)
        for r in subs:
            final = r.final_url or r.url
            if not r.ok:
                result.errors.append(f"{r.url}: {r.error}")
            elif final not in seen:  # skip redirects that land on a page we already have
                seen.add(final)
                fetched.append(r)

        result.pages_visited = [r.final_url or r.url for r in fetched]
        cleaned = [clean(r.final_url or r.url, r.html) for r in fetched]
        cleaned = [c for c in cleaned if c.markdown or c.emails]

        data, usage, llm_errors = await extract(domain, cleaned)
        result.errors += llm_errors
        result.usage = usage
        if data is None:
            return result

        # external search fallback: only when the site itself didn't give us leaders
        if search_enabled():
            if not data.team:
                leaders, u2, errs = await find_leaders(domain)
                data.team = leaders
                result.usage = _add_usage(result.usage, u2)
                result.errors += errs
            if data.team:
                data.team, errs = await add_linkedin(domain, data.team)
                result.errors += errs

        data.confidence = blend_confidence(data, len(fetched), attempted)
        result.data = data
        thin = len(fetched) < 2 or not data.contacts or not data.team
        result.status = Status.PARTIAL if thin else Status.OK
    except Exception as e:  # last-resort guard: one domain must never crash the run
        result.errors.append(f"unexpected: {type(e).__name__}: {e}")
    return result