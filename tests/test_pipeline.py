import asyncio
from unittest.mock import AsyncMock

import pytest

from enricher import pipeline
from enricher.browser import FetchResult
from enricher.graph import Selection
from enricher.schema import TeamMember, Usage


def test_math(data):
    assert pipeline.normalize_domain(" HTTPS://Acme.io/path ") == "acme.io"
    assert pipeline.blend_confidence(data, 1, 2) == 0.59


async def test_dns():
    session = AsyncMock()
    session.fetch.return_value = FetchResult("x", error="DNS")
    r = await pipeline.process_domain("bad.invalid", session)
    assert r.status == "failed" and "DNS" in r.errors[0]


async def test_extract_failure(monkeypatch):
    session = AsyncMock()
    session.fetch.return_value = FetchResult("https://acme.io", html="<p>Real content</p>")
    monkeypatch.setattr(
        "enricher.graph.extract", AsyncMock(return_value=(None, Usage(), ["invalid"]))
    )
    r = await pipeline.process_domain("acme.io", session)
    assert r.status == "failed" and "invalid" in r.errors


@pytest.mark.parametrize("navigation", [None, Selection(indices=[0, 0, 99, -1])])
async def test_search_and_navigation(monkeypatch, data, navigation):
    monkeypatch.setenv("TAVILY_API_KEY", "fake")
    monkeypatch.setenv("LLM_NAVIGATION", "1")
    data.contacts = ["hello@acme.io"]
    person = TeamMember(name="Ana Lee", title="CEO", employer="Acme")

    async def fetch(url):
        if "bad.invalid" in url:
            raise RuntimeError("broken")
        return FetchResult(url, html='<p>Acme tools</p><a href="/story">Story</a>')

    session = AsyncMock()
    session.fetch.side_effect = fetch
    for name, result in {
        "_complete": (
            navigation,
            Usage(prompt_tokens=1),
            [] if navigation else ["navigation unavailable"],
        ),
        "extract": (data, Usage(prompt_tokens=2), []),
        "find_leaders": ([person], Usage(prompt_tokens=3), []),
        "add_linkedin": ([person], []),
    }.items():
        monkeypatch.setattr("enricher.graph." + name, AsyncMock(return_value=result))
    bad, ok = await asyncio.gather(
        *(pipeline.process_domain(d, session) for d in ["bad.invalid", "acme.io"])
    )
    assert bad.status == "failed" and "broken" in bad.errors[0]
    assert ok.status == "ok" and ok.data.team == [person] and ok.usage.prompt_tokens == 6
    assert ("https://acme.io/story" in ok.pages_visited) == bool(navigation)
    assert "https://acme.io/about" in ok.pages_visited
    assert bool(ok.errors) == (navigation is None)
