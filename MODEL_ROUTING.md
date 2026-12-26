# OpenRouter model routing and daily delivery

## Free model priority

The default ordered fallback chain is:

1. `qwen/qwen3.8-27b:free` — primary extraction model; selected for professional-workflow, research, multilingual and structured evidence extraction.
2. `nvidia/nemotron-3-ultra:free` — reasoning fallback for ambiguous job descriptions and cross-field consistency.
3. `z-ai/glm-5.3:free` — final fallback for complex reasoning and robust extraction.

This is an engineering priority based on current OpenRouter model descriptions and task fit, not a claim that a benchmark has proven this exact ranking for this repository. The models must be re-evaluated against a labeled set of German medtech vacancies before calling the order empirically optimal. Free endpoint availability and rate limits can change.

## Token policy

- Deterministic URL/domain/job-signal filters run before LLM calls.
- One valid model response ends processing for that candidate. REVIEW is a valid result and does not trigger another model call.
- The next model is called only if the previous endpoint fails, returns invalid JSON, or omits required verification fields.
- Input evidence is capped at 3,600 characters and output at 600 tokens to avoid truncation of the structured record while limiting token use.
- A persistent ceiling of 45 OpenRouter requests per Tehran calendar day leaves headroom below the published 50-requests/day free-variant limit. The count is stored in the META tab, so multiple manual/scheduled runs on the same day share one budget. If the ceiling is reached, remaining candidates go to REVIEW for the next scheduled run.
- HTTP 429 stops model fallback immediately; retrying other models after a rate limit can consume more of the daily request allowance.
- API-reported prompt/completion/total token counts, model names, and fallback calls are written to META for each run. If the provider omits usage, the reported count may be zero and is not an estimate.

## Firecrawl policy

The existing seven specialized search queries are retained. The per-run scrape cap remains 12, candidate cap 60, and per-query result cap 8. Search/scrape/error counters are recorded in META. This controls scrape volume without reducing the search-query coverage; actual account credits must still be checked against Firecrawl usage data.

## Sheets and Telegram

Existing spreadsheet rows are retained. New columns are appended, not substituted for existing columns. New verified jobs go to ALL JOBS and their matching category tab; uncertain candidates go to REVIEW QUEUE. A complete workbook is exported and sent to the configured Telegram topic on every scheduled run, including days with no newly verified jobs.

## Schedule

GitHub Actions runs daily at 07:30 UTC, equivalent to 11:00 Asia/Tehran (UTC+03:30). Manual `workflow_dispatch` remains available.
