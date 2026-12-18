from unittest.mock import AsyncMock

import pytest

from enricher.browser import BrowserSession


@pytest.mark.parametrize(
    "status,title,html,blocked",
    [
        (403, "", "", True),
        (200, "just a moment", "", True),
        (200, "", "captcha" + "x" * 16000, False),
    ],
)
def test_blocks(status, title, html, blocked):
    assert BrowserSession._looks_blocked(status, title, html) == blocked


@pytest.mark.parametrize("stage", ["open", "close"])
async def test_lifecycle(stage):
    session = BrowserSession()
    session._ctx = AsyncMock()
    page = session._ctx.new_page.return_value
    if stage == "open":
        session._ctx.new_page.side_effect = RuntimeError("open")
    else:
        page.goto.side_effect = RuntimeError("navigation")
        page.close.side_effect = RuntimeError("close")
    result = await session.fetch("https://acme.test", retries=0)
    assert ("open" if stage == "open" else "navigation") in result.error
