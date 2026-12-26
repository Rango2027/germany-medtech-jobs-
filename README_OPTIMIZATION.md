# Job Intelligence Engine — optimization notes

Incremental hardening of the existing Germany MedTech scraper. It retains the Python package, GitHub Actions entry point, existing secret names, existing Google Sheets tabs, original first 15 columns, and descending sort by column A.

## Data preservation
- Existing job rows are not deleted or rewritten.
- Existing 15 columns remain in their original order; new verification and matching fields are appended.
- A new REVIEW QUEUE tab receives uncertain candidates. Existing tabs are retained.
- META is updated cell-by-cell; the former clear-and-rewrite behavior is removed.
- No GitHub Actions secret names are changed.

## Quality controls
- Search results are screened for job signals before any page scrape.
- Scraping is reserved for job-like pages with insufficient search-result text and capped per run.
- OpenRouter JSON is checked for a specific vacancy, employer, confidence, and explicit Germany evidence.
- Uncertain records are routed to REVIEW QUEUE, not reported as verified vacancies.
- Unknown HEAD responses are not treated as proof of expiry.
- Publication dates are never fabricated from the current date.

## Firecrawl
Tune MAX_RESULTS_PER_QUERY, MAX_NEW_SCRAPES_PER_RUN and MAX_CANDIDATES_PER_RUN with repository variables. Query rotation is tracked in META. Search coverage stays broad while page scraping is selective.

## OpenRouter
OPENROUTER_FREE_MODELS accepts a comma-separated fallback chain of currently available free model IDs. Default fallback order: qwen/qwen3.8-27b:free, nvidia/nemotron-3-ultra:free, z-ai/glm-5.3:free. Free model availability can change. OPENROUTER_MAX_INPUT_CHARS and OPENROUTER_MAX_OUTPUT_TOKENS control token budgets. Free model routing is not deterministic; monitor META counters and verification notes.

## Existing GitHub Actions secrets retained
FIRECRAWL_API_KEY, OPENROUTER_API_KEY, GOOGLE_SERVICE_ACCOUNT_JSON, GOOGLE_SHEET_ID, TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, TELEGRAM_THREAD_ID.
No additional secret is required.

## Date continuity
- The first optimized run uses the configured historical start date (2026-11-16), even if legacy META contains a later resume date.
- The backfill-complete marker is written only after every search query succeeds.
- Later runs resume from the last successful Tehran-date checkpoint with a two-day overlap.
- Existing rows are preserved; rows without verification metadata are labeled LEGACY_UNVERIFIED and do not block a fresh verification.
- A manual workflow_dispatch runs the same tests and scraper as the scheduled workflow.
