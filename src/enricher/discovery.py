from __future__ import annotations

from urllib.parse import urljoin, urlparse

from bs4 import BeautifulSoup

# keyword -> weight. Checked against the URL path and the link's visible text.
POSITIVE = {
    "about": 10,
    "team": 10,
    "leadership": 9,
    "company": 8,
    "contact": 8,
    "people": 6,
    "founders": 9,
    "management": 7,
    "pricing": 5,
    "who-we-are": 8,
}
# pages that are large, noisy and rarely hold company/contact facts
NEGATIVE = (
    "blog",
    "docs",
    "documentation",
    "changelog",
    "legal",
    "privacy",
    "terms",
    "login",
    "signin",
    "signup",
    "register",
    "cookie",
    "careers",
    "jobs",
    "status",
    "support/",
    "community",
    "events",
    "customers",
    "case-stud",
    "tag",
    "category",
    "search",
    "api",
    "download",
    "press-kit",
    "solutions",
    "product",
    "press",
    "partners",
    "customer",
)
SKIP_EXT = (".pdf", ".png", ".jpg", ".jpeg", ".svg", ".gif", ".zip", ".xml", ".json", ".css", ".js")
# tried directly when the homepage links don't reveal enough (menus built by JS, etc.)
CATEGORIES = {
    "about": ("about", "company", "who-we-are", "our-story"),
    "team": ("team", "leadership", "founders", "people", "management"),
    "contact": ("contact", "sales"),
    "pricing": ("pricing",),
}
FALLBACKS = {
    "about": ("/about", "/about-us", "/company"),
    "team": ("/team", "/leadership"),
    "contact": ("/contact", "/contact-us"),
}


def _category(url: str) -> str | None:
    path = urlparse(url).path.lower()
    for cat, kws in CATEGORIES.items():
        if any(k in path for k in kws):
            return cat
    return None


def _host(url: str) -> str:
    return urlparse(url).netloc.lower().removeprefix("www.")


def _normalize(url: str) -> str:
    """Drop fragment and query, lowercase host, strip trailing slash."""
    p = urlparse(url)
    path = p.path.rstrip("/") or ""
    return f"{p.scheme}://{p.netloc.lower()}{path}"


def extract_links(html: str, base_url: str) -> list[tuple[str, str]]:
    """Return unique same-site (url, anchor_text) pairs found in the HTML."""
    soup = BeautifulSoup(html, "lxml")
    base_host = _host(base_url)
    seen: dict[str, str] = {}
    for a in soup.find_all("a", href=True):
        href = a["href"].strip()
        if href.startswith(("mailto:", "tel:", "javascript:", "#")):
            continue
        url = _normalize(urljoin(base_url, href))
        p = urlparse(url)
        if p.scheme not in ("http", "https") or _host(url) != base_host:
            continue
        if p.path.lower().endswith(SKIP_EXT):
            continue
        text = a.get_text(" ", strip=True)[:80]
        seen.setdefault(url, text)  # keep the first anchor text per URL
    return list(seen.items())


def score_link(url: str, text: str) -> int:
    """Higher = more likely to contain company, team or contact info."""
    path = urlparse(url).path.lower()
    haystack_path = path + "/"
    label = text.lower()
    if any(n in haystack_path for n in NEGATIVE):
        return -1
    score = 0
    for kw, weight in POSITIVE.items():
        if kw in path:
            score += weight
        if kw in label:
            score += weight // 2
    depth = len([s for s in path.split("/") if s])
    if depth > 2:
        score -= 3 * (depth - 2)  # deep pages are usually articles/docs, not core pages
    return score


def discover(base_url: str, html: str, max_pages: int = 5) -> list[str]:
    """Best page per category first, then guessed paths for categories still missing."""
    homepage = _normalize(base_url)
    scored = sorted(
        ((score_link(u, t), u) for u, t in extract_links(html, base_url) if u != homepage),
        reverse=True,
    )
    best: dict[str, str] = {}
    for score, url in scored:
        cat = _category(url)
        if score > 0 and cat and cat not in best:
            best[cat] = url

    root = f"{urlparse(base_url).scheme}://{urlparse(base_url).netloc}"
    for cat, paths in FALLBACKS.items():
        if cat not in best:
            best[cat] = _normalize(root + paths[0])  # guess; a 404 is handled later

    return list(best.values())[:max_pages]
