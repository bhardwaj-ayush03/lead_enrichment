from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Self

from playwright.async_api import (
    Browser,
    BrowserContext,
    Playwright,
    Route,
    async_playwright,
)
from playwright.async_api import Error as PlaywrightError
from playwright.async_api import TimeoutError as PlaywrightTimeout

log = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
SKIP_RESOURCES = {"image", "media", "font"}  # we only need text, saves time and bandwidth
BLOCK_STATUS = {401, 403, 429, 503}
BLOCK_MARKERS = (
    "just a moment",
    "verify you are human",
    "attention required",
    "access denied",
    "captcha",
    "are you a robot",
)
PERMANENT_ERRORS = ("ERR_NAME_NOT_RESOLVED", "ERR_CERT", "ERR_SSL", "ERR_INVALID_URL")


@dataclass
class FetchResult:
    url: str
    html: str = ""
    final_url: str = ""  # after redirects
    status_code: int | None = None
    error: str | None = None
    blocked: bool = False
    permanent: bool = False

    @property
    def ok(self) -> bool:
        """Return whether the fetch produced usable HTML."""
        return self.error is None and bool(self.html)


class BrowserSession:
    """One browser + one context shared by all pages (cheap), pages opened per fetch."""

    def __init__(self, timeout_ms: int = 20_000, max_concurrency: int = 3) -> None:
        self.timeout_ms = timeout_ms
        self._sem = asyncio.Semaphore(max_concurrency)
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._ctx: BrowserContext | None = None

    async def __aenter__(self) -> Self:
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(headless=True)
        self._ctx = await self._browser.new_context(
            user_agent=USER_AGENT, viewport={"width": 1366, "height": 768}
        )
        await self._ctx.route("**/*", self._filter_resources)
        return self

    async def __aexit__(self, *exc: object) -> None:
        if self._ctx:
            await self._ctx.close()
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()

    @staticmethod
    async def _filter_resources(route: Route) -> None:
        if route.request.resource_type in SKIP_RESOURCES:
            await route.abort()
        else:
            await route.continue_()

    async def fetch(self, url: str, retries: int = 2) -> FetchResult:
        """Fetch a URL with retries. Never raises."""
        result = FetchResult(url=url, error="not attempted")
        async with self._sem:
            for attempt in range(retries + 1):
                result = await self._fetch_once(url)
                # don't retry permanent outcomes: success, 404, or a bot block
                if result.ok or result.blocked or result.permanent or result.status_code == 404:
                    return result
                if attempt < retries:
                    delay = 2**attempt  # 1s, 2s
                    log.warning(
                        "retry %d for %s in %ss (%s)", attempt + 1, url, delay, result.error
                    )
                    await asyncio.sleep(delay)
        return result

    async def _fetch_once(self, url: str) -> FetchResult:
        assert self._ctx is not None, "use 'async with BrowserSession()'"
        page = None
        try:
            page = await self._ctx.new_page()
            response = await page.goto(url, wait_until="domcontentloaded", timeout=self.timeout_ms)
            status = response.status if response else None

            # give JS a short chance to finish rendering; never fail if it doesn't settle
            try:
                await page.wait_for_load_state("networkidle", timeout=3_000)
            except PlaywrightTimeout:
                pass

            html = await page.content()
            title = (await page.title()).lower()
            res = FetchResult(url=url, html=html, final_url=page.url, status_code=status)

            if self._looks_blocked(status, title, html):
                res.blocked = True
                res.error = f"blocked by bot protection (status={status})"
            elif status is not None and status >= 400:
                res.error = f"HTTP {status}"
            return res

        except PlaywrightTimeout:
            return FetchResult(url=url, error=f"timeout after {self.timeout_ms}ms")

        except PlaywrightError as e:
            msg = str(e).splitlines()[0]
            return FetchResult(
                url=url,
                error=f"browser error: {msg}",
                permanent=any(code in msg for code in PERMANENT_ERRORS),
            )
        except Exception as e:  # last-resort guard so one page can't crash the run
            return FetchResult(url=url, error=f"unexpected: {type(e).__name__}: {e}")
        finally:
            if page is not None:
                try:
                    await page.close()
                except Exception as exc:
                    log.warning("Could not close page for %s: %s", url, exc)

    @staticmethod
    def _looks_blocked(status: int | None, title: str, html: str) -> bool:
        if status in BLOCK_STATUS:
            return True
        # marker text only counts on short pages or in the title, to avoid false positives
        if any(m in title for m in BLOCK_MARKERS):
            return True
        return len(html) < 15_000 and any(m in html.lower() for m in BLOCK_MARKERS)
