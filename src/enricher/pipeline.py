from __future__ import annotations

from .browser import BrowserSession
from .graph import Context, graph
from .graph import blend_confidence as blend_confidence
from .schema import DomainResult, Status


def normalize_domain(raw: str) -> str:
    """Strip the HTTP scheme and path from a domain input."""
    d = raw.strip().lower().removeprefix("https://").removeprefix("http://")
    return d.split("/")[0]


async def process_domain(domain: str, session: BrowserSession, max_pages: int = 5) -> DomainResult:
    """Run one isolated graph with a shared browser."""
    result = DomainResult(domain=normalize_domain(domain), status=Status.FAILED)
    try:
        state = await graph.ainvoke({"domain": result.domain}, context=Context(session, max_pages))
        return DomainResult.model_validate(state)
    except Exception as exc:
        result.errors.append(f"unexpected: {type(exc).__name__}: {exc}")
        return result
