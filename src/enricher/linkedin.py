from __future__ import annotations

import re
from urllib.parse import urlsplit


def linkedin_url(value: str, kind: str = "in") -> str | None:
    """Validate the origin and return a canonical profile or company URL."""
    try:
        parsed = urlsplit(value)
    except ValueError:
        return None
    if parsed.scheme not in ("http", "https") or not re.fullmatch(
        r"(?:[a-z0-9-]+\.)*linkedin\.com", parsed.netloc.lower()
    ):
        return None
    path = parsed.path.rstrip("/")
    if not re.fullmatch(rf"/{kind}/[\w%-]+", path):
        return None
    return "https://www.linkedin.com" + path
