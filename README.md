# Autonomous lead enrichment

Turn company domains into a JSON file of company summaries, target audiences, public email addresses and leadership profiles. Each domain has its own status, source pages, errors and estimated LLM usage. See [the three-domain sample](output/output.json).

## Run locally

Install Python 3.14 and [uv](https://docs.astral.sh/uv/). From the repository root, run the following commands on a fresh clone.

```sh
uv sync --locked
uv run playwright install chromium
cp .env.example .env
```

Fill in at least one LLM key in the local `.env`. Leave unused settings empty. Keep this file private.

| Setting | Purpose |
| --- | --- |
| GROQ_API_KEY | Primary structured extraction |
| OPENROUTER_API_KEY | Fallback, or the sole provider if Groq is absent |
| TAVILY_API_KEY | Optional leadership and LinkedIn search |
| GROQ_MODEL | Defaults to `openai/gpt-oss-120b` |
| OPENROUTER_MODEL | Defaults to `google/gemma-4-31b-it:free` |

```sh
# Postman, Supabase and Vapi. Overwrites output/output.json.
uv run enrich
# Custom batch with an intentionally invalid domain
uv run python -m enricher.main postman.com bad.invalid -o output/demo.json
# Optional extra structured call to choose subpages
LLM_NAVIGATION=1 uv run enrich supabase.com -o output/navigation.json
```

For pip environments, install with `python -m pip install -r requirements.txt`, then run `python -m playwright install chromium` and `enrich` in the activated environment.

## How a domain moves through the graph

Each batch shares one Chromium session. LangGraph passes the browser through runtime context and keeps independent state for each domain. In the first three decisions, True means processing stopped. After leadership search, True means a team was found and profile lookup can run.

```mermaid
---
config:
  flowchart:
    curve: linear
---
graph TD;
	__start__([<p>__start__</p>]):::first
	fetch_home(fetch_home)
	discover_and_fetch(discover_and_fetch)
	clean_pages(clean_pages)
	extract(extract)
	search_leaders(search_leaders)
	find_linkedin(find_linkedin)
	finalize(finalize)
	__end__([<p>__end__</p>]):::last
	__start__ --> fetch_home;
	clean_pages -. &nbsp;False&nbsp; .-> extract;
	clean_pages -. &nbsp;True&nbsp; .-> finalize;
	discover_and_fetch -. &nbsp;False&nbsp; .-> clean_pages;
	discover_and_fetch -. &nbsp;True&nbsp; .-> finalize;
	extract -.-> finalize;
	extract -.-> find_linkedin;
	extract -.-> search_leaders;
	fetch_home -. &nbsp;False&nbsp; .-> discover_and_fetch;
	fetch_home -. &nbsp;True&nbsp; .-> finalize;
	find_linkedin --> finalize;
	search_leaders -. &nbsp;False&nbsp; .-> finalize;
	search_leaders -. &nbsp;True&nbsp; .-> find_linkedin;
	finalize --> __end__;
	classDef default fill:#f2f0ff,line-height:1.2
	classDef first fill-opacity:0
	classDef last fill:#bfb6fc

```

1. **Browse.** Playwright renders JavaScript with at most three active pages. It skips media, images and fonts. A 20-second navigation timeout and two retries with backoff bound transient navigation failures. A 404, detected challenge or permanent DNS failure ends that fetch.
2. **Choose pages.** Rank same-host links by category and depth. Guess missing about, team and contact paths. Optional LLM navigation selects indices from up to 60 candidate URLs. Invalid indices are ignored and keyword choices fill remaining slots. Deduplicate redirects before extraction.
3. **Clean.** Capture email and LinkedIn signals before stripping the footer. Prefer Trafilatura Markdown unless it retains less than half the fallback text. Limit each page to 12,000 characters and the combined body text to 28,000, plus metadata and signals. Run `uv run python -m scripts.try_clean` to compare raw and cleaned sizes.
4. **Extract.** Instructor validates JSON against Pydantic models. LLM calls run serially to reduce rate pressure. On 429 responses the outer loop waits and tries up to three times per provider before falling back. SDK retries may add latency.
5. **Check evidence.** A testimonial once produced a customer executive as a company employee. The filter now requires a name in context, an employer match and either a leadership-page mention or an executive title. Site profiles must match observed LinkedIn paths. If no team survives, optional Tavily search checks proximity to the brand in snippets. Up to four missing profiles are searched by name and company.
6. **Score.** Confidence combines 40% model estimate, 30% unique pages fetched per attempt and 30% completeness across overview, audience, contacts, team and at least one profile. It measures coverage, not a calibrated probability.

## Reading results

The output array follows input order. A failed homepage can produce a record like this.

```json
{"domain":"bad.invalid","status":"failed","data":null,"pages_visited":[],"errors":["homepage: DNS failure"],"usage":{"prompt_tokens":0,"completion_tokens":0,"estimated_cost_usd":0.0}}
```

A successful extraction has `data.overview`, `icp`, `contacts`, `team` and `confidence`. A result is partial when it has fewer than two usable fetches, no contacts or no team. Otherwise it is ok. Individual page failures can still appear in errors. Missing profiles remain null.

## Costs and limitations

[Groq GPT-OSS 120B](https://console.groq.com/docs/model/openai/gpt-oss-120b) estimates use $0.33 per million input tokens, $0.17 for cached input and $0.71 for output. Usage sums reported successful completions, including optional navigation and leader extraction. Free OpenRouter models count as zero. Unknown rates log a warning and record zero. Failed attempts and Tavily fees may be missing. Treat totals as estimates.

Use trusted public domains only. Sites change, block automation or omit staff details. Name matching cannot establish identity, and sentence splitting can misread abbreviations. Free endpoints may throttle or disappear. Review results before outreach. Browser startup and file permission errors affect the entire command.

LangGraph supports optional LangSmith tracing. Set LANGSMITH_TRACING=true, LANGSMITH_API_KEY and LANGSMITH_PROJECT only if authorized to send graph state, including page content and contacts, to LangSmith. Tracing is unnecessary for local use.

## Offline checks

```sh
uv run pytest -q
uv run ruff check
uv run ruff format --check
```

Tests use HTML fixtures and fake browser and provider calls. The scripts under `scripts/` are separate live checks and can consume API credits.
