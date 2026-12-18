from __future__ import annotations

import asyncio
import os
import re
import unicodedata
from urllib.parse import urlparse

from dotenv import load_dotenv
from tavily import AsyncTavilyClient

from .extractor import EXEC_TITLE_RE, _complete
from .linkedin import linkedin_url
from .schema import LeadersExtraction, TeamMember, Usage

load_dotenv()

LEADERS_PROMPT = """You extract a company's leadership from web search snippets.
Rules:
- Only people explicitly stated in the snippets to be a founder or C-level executive (CEO, CTO, COO, CFO, president) OF THE COMPANY NAMED BELOW.
- Do NOT include investors, advisors, customers, journalists, podcast hosts, or people at other companies.
- Use only the snippets. Never use outside knowledge. If no such person appears, return an empty list.
- Set employer to the company name. Leave linkedin_url null."""


def search_enabled() -> bool:
    """Return whether a Tavily API key is configured."""
    return bool(os.getenv("TAVILY_API_KEY"))


def _brand(domain: str) -> str:
    return re.sub(r"[^a-z0-9]", "", domain.split(".")[0].lower())


def _ascii(s: str) -> str:
    return unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()


def _near(name: str, brand: str, ctx: str, window: int = 300) -> bool:
    """True if the person's name appears within `window` chars of the company name."""
    n = _ascii(name)
    for m in re.finditer(re.escape(n), ctx):
        seg = re.sub(r"[^a-z0-9]", "", ctx[max(0, m.start() - window) : m.end() + window])
        if brand in seg:
            return True
    return False


async def find_leaders(
    domain: str, max_people: int = 4
) -> tuple[list[TeamMember], Usage, list[str]]:
    """Search the web for founders/C-level when the site itself doesn't list them."""
    brand = _brand(domain)
    try:
        client = AsyncTavilyClient(api_key=os.environ["TAVILY_API_KEY"])
        resp = await client.search(
            query=f"{brand} {domain} company founders CEO CTO leadership team",
            max_results=6,
            search_depth="basic",
        )
        results = resp.get("results", [])
        if not results:
            return [], Usage(), ["search: no results for leaders"]

        context = f"Company: {brand} ({domain})\n\n" + "\n\n".join(
            f"SOURCE: {r['url']}\n{r.get('title', '')}\n{r.get('content', '')}" for r in results
        )
        data, usage, errors = await _complete(LeadersExtraction, LEADERS_PROMPT, context)
        if data is None:
            return [], usage, errors

        ctx = _ascii(context)
        leaders = [
            m
            for m in data.team
            if _near(m.name, brand, ctx)  # name sits next to the company name
            and brand in re.sub(r"[^a-z0-9]", "", _ascii(m.employer))
            and EXEC_TITLE_RE.search(m.title or "")
        ]
        for m in leaders:
            m.linkedin_url = None  # only the verified LinkedIn lookup may set this
        return leaders[:max_people], usage, errors

    except Exception as e:
        return [], Usage(), [f"search: {type(e).__name__}: {str(e)[:160]}"]


async def _linkedin_for(client: AsyncTavilyClient, member: TeamMember, brand: str) -> str | None:
    parts = _ascii(member.name).split()
    if len(parts) < 2:
        return None
    first, last = parts[0], parts[-1]
    resp = await client.search(
        query=f"{member.name} {brand} linkedin",
        include_domains=["linkedin.com"],
        max_results=5,
        search_depth="basic",
    )
    for r in resp.get("results", []):
        profile = linkedin_url(r["url"])
        if not profile:
            continue
        path = urlparse(profile).path
        slug = re.sub(r"[^a-z]", "", _ascii(path.split("/in/")[-1]))
        text = _ascii(f"{r.get('title', '')} {r.get('content', '')}")
        if (
            first in slug and last in slug and brand in text
        ):  # name matches URL AND company mentioned
            return f"https://www.linkedin.com{path.rstrip('/')}"
    return None


async def add_linkedin(
    domain: str, team: list[TeamMember], max_lookups: int = 4
) -> tuple[list[TeamMember], list[str]]:
    """Fill missing LinkedIn URLs using a LinkedIn-restricted search. Never raises."""
    brand = _brand(domain)
    errors: list[str] = []
    todo = [m for m in team if not m.linkedin_url][:max_lookups]
    if not todo:
        return team, errors
    try:
        client = AsyncTavilyClient(api_key=os.environ["TAVILY_API_KEY"])
        found = await asyncio.gather(
            *(_linkedin_for(client, m, brand) for m in todo), return_exceptions=True
        )
        for m, url in zip(todo, found):
            if isinstance(url, Exception):
                errors.append(f"linkedin lookup for {m.name}: {type(url).__name__}")
            elif url:
                m.linkedin_url = url
    except Exception as e:
        errors.append(f"search: {type(e).__name__}: {str(e)[:160]}")
    return team, errors
