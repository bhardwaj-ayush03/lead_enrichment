from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

import trafilatura
from bs4 import BeautifulSoup, Comment

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
# things that look like emails but aren't (retina image names, tracking, placeholders)
JUNK_EMAIL_PARTS = ("sentry", "wixpress", "example.com", "domain.com", "your@", "email@")
JUNK_EMAIL_SUFFIX = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp", ".css", ".js")

NOISE_TAGS = [
    "script",
    "style",
    "svg",
    "noscript",
    "iframe",
    "template",
    "canvas",
    "video",
    "audio",
]
LAYOUT_TAGS = ["nav", "header", "footer", "aside", "form"]  # only removed in the fallback cleaner


@dataclass
class CleanedPage:
    url: str
    markdown: str = ""
    title: str = ""
    meta_description: str = ""
    emails: list[str] = field(default_factory=list)
    linkedin_people: list[str] = field(default_factory=list)
    linkedin_company: list[str] = field(default_factory=list)
    raw_chars: int = 0

    @property
    def clean_chars(self) -> int:
        """Count characters in the cleaned Markdown."""
        return len(self.markdown)

    @property
    def approx_tokens(self) -> int:
        """Estimate token count from the cleaned text length."""
        return self.clean_chars // 4  # rough rule of thumb: ~4 chars per token


def _norm_linkedin(url: str) -> str:
    p = urlparse(url.strip())
    return f"https://www.linkedin.com{p.path.rstrip('/')}"


def _valid_email(e: str) -> bool:
    e = e.lower()
    return not (e.endswith(JUNK_EMAIL_SUFFIX) or any(j in e for j in JUNK_EMAIL_PARTS))


def _extract_signals(soup: BeautifulSoup) -> tuple[list[str], list[str], list[str]]:
    """Emails and LinkedIn URLs from the RAW page (before nav/footer are stripped)."""
    emails: set[str] = set()
    people: set[str] = set()
    company: set[str] = set()

    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.lower().startswith("mailto:"):
            addr = href[7:].split("?")[0].strip().lower()
            if EMAIL_RE.fullmatch(addr) and _valid_email(addr):
                emails.add(addr)
        elif "linkedin.com/in/" in href:
            people.add(_norm_linkedin(href))
        elif "linkedin.com/company/" in href:
            company.add(_norm_linkedin(href))

    # visible text emails (scripts and styles removed from a copy so JSON blobs don't pollute)
    text_soup = BeautifulSoup(str(soup), "lxml")
    for t in text_soup(["script", "style"]):
        t.decompose()
    for m in EMAIL_RE.findall(text_soup.get_text(" ")):
        if _valid_email(m):
            emails.add(m.lower())

    return sorted(emails), sorted(people), sorted(company)


def _strip_noise(soup: BeautifulSoup) -> None:
    for tag in soup(NOISE_TAGS):
        tag.decompose()
    for c in soup.find_all(string=lambda s: isinstance(s, Comment)):
        c.extract()


def _fallback_text(soup: BeautifulSoup) -> str:
    """Used when trafilatura returns too little (common on marketing pages)."""
    for tag in soup(LAYOUT_TAGS):
        tag.decompose()
    lines, seen = [], set()
    for raw in soup.get_text("\n").splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if len(line) < 3 or line in seen:
            continue
        seen.add(line)
        lines.append(line)
    return "\n".join(lines)


def _meta(soup: BeautifulSoup) -> tuple[str, str]:
    title = soup.title.get_text(strip=True) if soup.title else ""
    desc = ""
    for attrs in ({"name": "description"}, {"property": "og:description"}):
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            desc = tag["content"].strip()
            break
    return title, desc


def clean(url: str, html: str, max_chars: int = 12_000) -> CleanedPage:
    """Raw HTML -> small markdown plus structured signals. Never raises on bad HTML."""
    page = CleanedPage(url=url, raw_chars=len(html))
    if not html:
        return page
    try:
        soup = BeautifulSoup(html, "lxml")
        page.emails, page.linkedin_people, page.linkedin_company = _extract_signals(soup)
        page.title, page.meta_description = _meta(soup)

        _strip_noise(soup)

        tf = (
            trafilatura.extract(
                str(soup),
                output_format="markdown",
                include_tables=True,
                include_links=False,
                include_images=False,
                favor_recall=True,
            )
            or ""
        )
        fb = _fallback_text(BeautifulSoup(str(soup), "lxml"))

        # trafilatura is cleaner, but on marketing pages it often drops most of the content.
        # Keep it only if it retained at least half as much as the simple cleaner.
        text = tf if len(tf) >= 0.5 * len(fb) else fb

        page.markdown = text[:max_chars]
    except Exception:  # a parsing failure must not kill the domain
        page.markdown = ""
    return page
