from __future__ import annotations

import argparse
import asyncio
import json
import logging
from pathlib import Path

from .browser import BrowserSession
from .pipeline import process_domain

DEFAULT_DOMAINS = ["postman.com", "supabase.com", "vapi.ai"]


async def run(domains: list[str], out: Path) -> None:
    """Enrich domains concurrently, write JSON and print a summary."""
    async with BrowserSession() as session:
        results = await asyncio.gather(*(process_domain(d, session) for d in domains))

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps([r.model_dump(mode="json") for r in results], indent=2))

    print(
        f"\n{'domain':20} {'status':8} {'pages':>5} {'confidence':>10} {'tokens':>8} {'cost $':>9}"
    )
    for r in results:
        conf = r.data.confidence if r.data else 0.0
        tokens = r.usage.prompt_tokens + r.usage.completion_tokens
        print(
            f"{r.domain:20} {r.status.value:8} {len(r.pages_visited):>5} {conf:>10} "
            f"{tokens:>8} {r.usage.estimated_cost_usd:>9.5f}"
        )
    print(f"\nWrote {out}")


def main() -> None:
    """Parse CLI options and run the enrichment pipeline."""
    ap = argparse.ArgumentParser(description="Autonomous lead enrichment agent")
    ap.add_argument("domains", nargs="*", default=DEFAULT_DOMAINS, help="company domains")
    ap.add_argument("-o", "--out", type=Path, default=Path("output/output.json"))
    args = ap.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    asyncio.run(run(args.domains, args.out))


if __name__ == "__main__":
    main()
