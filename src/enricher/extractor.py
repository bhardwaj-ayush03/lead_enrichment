from __future__ import annotations
import re
import logging
import os
from dataclasses import dataclass
from urllib.parse import urlparse

import instructor
from dotenv import load_dotenv
from openai import AsyncOpenAI

from .cleaner import CleanedPage
from .schema import LLMExtraction, Usage
import asyncio

load_dotenv()
log = logging.getLogger(__name__)

# USD per 1M tokens (input, output). Approximate, verify against the provider's pricing page.
PRICE_PER_M = {"groq": (0.59, 0.79), "openrouter": (0.0, 0.0)}  # openrouter: free-tier model
LEADERSHIP_PATHS = ("about", "team", "company", "leadership", "founders", "people", "management")
EXEC_TITLE_RE = re.compile(r"\b(co-?founder|founder|ceo|cto|coo|cfo|chief|president)\b", re.I)


def _on_leadership_page(name: str, pages: list[CleanedPage]) -> bool:
    n = name.lower()
    return any(
        n in p.markdown.lower() and any(k in urlparse(p.url).path.lower() for k in LEADERSHIP_PATHS)
        for p in pages
    )

SYSTEM_PROMPT = """You extract structured company intelligence from website content.
Rules:
- Use ONLY the provided content. Never use outside knowledge.
- If something is not present, return an empty list or a short honest answer. Never invent.
- overview: exactly 2 sentences on what the company does.
- icp: who the product is built for, e.g. "Developers building backend applications".
- contacts: only email addresses that appear in the content.
- team: only people who WORK AT this company (founders, executives, VPs, heads of departments), explicitly named with a role. Do NOT include customers or people quoted in testimonials or case studies, investors, advisors, press interviewees, or blog authors. If unsure whether someone works at the company, leave them out. Include linkedin_url only if it appears in the provided LinkedIn list and clearly belongs to that person (match by name in the URL).
- For every team member, set employer to the company they work for according to the content (for a testimonial, that is the customer's company, e.g. "Ring").
- confidence: 0.0 to 1.0. Lower it when pages are missing, content is thin, or team/contacts were not found."""


@dataclass
class Provider:
    name: str
    base_url: str
    api_key: str
    model: str


def get_providers() -> list[Provider]:
    """Primary first, fallback second. Providers without a key are skipped."""
    providers: list[Provider] = []
    if key := os.getenv("GROQ_API_KEY"):
        providers.append(Provider(
            "groq", "https://api.groq.com/openai/v1", key,
            os.getenv("GROQ_MODEL", "openai/gpt-oss-120b"),
        ))
    if key := os.getenv("OPENROUTER_API_KEY"):
        providers.append(Provider(
            "openrouter", "https://openrouter.ai/api/v1", key,
            os.getenv("OPENROUTER_MODEL", "google/gemma-4-31b-it:free"),
        ))
    return providers


def build_context(domain: str, pages: list[CleanedPage], max_chars: int = 28_000) -> str:
    emails = sorted({e for p in pages for e in p.emails})
    li_people = sorted({u for p in pages for u in p.linkedin_people})
    li_company = sorted({u for p in pages for u in p.linkedin_company})

    parts = [
        f"Company domain: {domain}",
        f"Emails found in links/text: {emails or 'none'}",
        f"LinkedIn company pages found: {li_company or 'none'}",
        f"LinkedIn personal profiles found: {li_people or 'none'}",
    ]
    per_page = max_chars // max(len(pages), 1)
    for p in pages:
        parts.append(
            f"\n=== PAGE: {p.url} ===\nTitle: {p.title}\n"
            f"Meta description: {p.meta_description}\n{p.markdown[:per_page]}"
        )
    return "\n".join(parts)


def _li_key(url: str) -> str:
    return urlparse(url).path.rstrip("/").lower()

def _ground(
    data: LLMExtraction, context: str, known_people: set[str], domain: str, pages: list[CleanedPage]
) -> LLMExtraction:
    """Drop anything the model produced that isn't actually supported by the source pages."""
    ctx = context.lower()
    data.contacts = [e for e in data.contacts if str(e).lower() in ctx]

    brand = re.sub(r"[^a-z0-9]", "", domain.split(".")[0].lower())
    data.team = [
        m for m in data.team
        if brand in re.sub(r"[^a-z0-9]", "", m.employer.lower())          # model says they work here
        and (
            _on_leadership_page(m.name, pages)                            # appears on an about/team page
            or EXEC_TITLE_RE.search(m.title or "")                        # or is clearly a founder/C-level
        )
    ]

    known = {_li_key(u) for u in known_people}
    for m in data.team:
        if m.linkedin_url and _li_key(m.linkedin_url) not in known:
            m.linkedin_url = None
    return data

_LLM_LOCK = asyncio.Semaphore(1)  # serialize LLM calls to stay under tokens-per-minute limits


def _retry_after(msg: str, default: float = 20.0) -> float:
    m = re.search(r"try again in (?:(\d+)m)?(\d+(?:\.\d+)?)s", msg)
    if not m:
        return default
    return min(float(m.group(1) or 0) * 60 + float(m.group(2)) + 1, 60.0)


async def _complete(response_model, system: str, user: str, max_retries: int = 2):
    """Generic structured LLM call with provider fallback and 429 backoff. Never raises."""
    errors: list[str] = []
    providers = get_providers()
    if not providers:
        return None, Usage(), ["no LLM API keys configured"]

    async with _LLM_LOCK:
        for prov in providers:
            client = instructor.from_openai(
                AsyncOpenAI(base_url=prov.base_url, api_key=prov.api_key),
                mode=instructor.Mode.JSON,
            )
            for attempt in range(3):
                try:
                    data, raw = await client.chat.completions.create_with_completion(
                        model=prov.model,
                        response_model=response_model,
                        max_retries=max_retries,
                        temperature=0,
                        messages=[
                            {"role": "system", "content": system},
                            {"role": "user", "content": user},
                        ],
                    )
                    u = getattr(raw, "usage", None)
                    pt = getattr(u, "prompt_tokens", 0) or 0
                    ct = getattr(u, "completion_tokens", 0) or 0
                    pin, pout = PRICE_PER_M.get(prov.name, (0.0, 0.0))
                    usage = Usage(
                        prompt_tokens=pt,
                        completion_tokens=ct,
                        estimated_cost_usd=round((pt * pin + ct * pout) / 1_000_000, 6),
                    )
                    return data, usage, errors
                except Exception as e:
                    msg = str(e)
                    if ("429" in msg or "rate limit" in msg.lower()) and attempt < 2:
                        wait = _retry_after(msg)
                        log.warning("%s rate limited, waiting %.0fs", prov.name, wait)
                        await asyncio.sleep(wait)
                        continue
                    errors.append(f"{prov.name}: {type(e).__name__}: {msg[:160]}")
                    break  # give up on this provider, try the next
    return None, Usage(), errors


async def extract(
    domain: str, pages: list[CleanedPage]
) -> tuple[LLMExtraction | None, Usage, list[str]]:
    """Extract company intelligence from cleaned pages. Never raises."""
    if not pages:
        return None, Usage(), ["no pages to extract from"]
    context = build_context(domain, pages)
    known_people = {u for p in pages for u in p.linkedin_people}
    data, usage, errors = await _complete(LLMExtraction, SYSTEM_PROMPT, context)
    if data is None:
        return None, usage, errors
    return _ground(data, context, known_people, domain, pages), usage, errors