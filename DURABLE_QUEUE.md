# Durable discovery and verification queue

The scraper uses two append-only Google Sheets tabs: `DISCOVERY QUERIES` and `DISCOVERY QUEUE`. Existing business-facing tabs, their headers, row order, and sort operation are unchanged.

## Execution sequence

1. Each search is identified by SHA-256 of normalized query + `since_date`. Only a query without a durable `SEARCHED` marker is sent to Firecrawl. A failed query is left unmarked and is retried independently.
2. All returned hits are appended to `DISCOVERY QUEUE` before the query is marked `SEARCHED`. Queue identity is SHA-256 of canonical URL (tracking parameters and fragments removed), globally across date windows and queries.
3. The worker reads only due, non-terminal queue rows. Scraped markdown and its SHA-256 fingerprint are saved before an OpenRouter request.
4. Before a model call the row is marked `LLM_IN_PROGRESS` with an eight-hour lease. Terminal outcomes (`VERIFIED`, `REVIEW_FINAL`, `REJECTED`, `SKIPPED`) are never submitted to the model again. Transient model/budget failures become `RETRY_LATER`; their retry time is durable.
5. Backfill completion requires all seven query checkpoints to be `SEARCHED` and no non-terminal queue rows, including items waiting for cooldown. The fixed initial date remains `2026-11-16`.
6. The previous run's 19 review candidates are migrated once. Since the previous META state records a successful completion of all searches, their URLs seed the queue and the seven existing searches are marked complete instead of being repeated.

## Delivery and cost controls

- Firecrawl search is not repeated for completed query/date pairs. Duplicate URLs across different queries or date windows are discarded before enrichment.
- Scrape is selective and bounded by `MAX_NEW_SCRAPES_PER_RUN`; page content is cached in the queue.
- OpenRouter daily quota is persisted in META. Models that fail are disabled for the rest of the Tehran day, avoiding repeated calls to the same unavailable model.
- Existing review rows remain visible; the queue is the source of truth for retry state.

## Delivery guarantee limitation

The queue prevents repeat calls for completed items and survives normal job restarts. No external LLM API + Google Sheets workflow can guarantee strict exactly-once billing across a process crash in the tiny interval after the provider returns a response but before the response is written to Sheets, unless the provider supports an idempotency key. The eight-hour `LLM_IN_PROGRESS` lease prevents immediate duplicate attempts; an abandoned item can be retried after the lease expires.
