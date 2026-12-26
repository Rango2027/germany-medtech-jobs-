import logging
import json
from datetime import datetime, timezone, timedelta
from typing import Dict, List
from zoneinfo import ZoneInfo
from src.config import INITIAL_START_DATE, MAX_NEW_SCRAPES_PER_RUN, MAX_CANDIDATES_PER_RUN, MIN_DAYS_BEFORE_EXPIRY, MIN_FIXED_EXPIRY_DATE, SEARCH_QUERIES, OPENROUTER_MAX_REQUESTS_PER_DAY
from src.firecrawl_client import FirecrawlClient
from src.llm_extractor import extract_job_data, RUN_STATS, reset_run_stats, set_request_limit
from src.sheets_manager import SheetsManager
from src.job_rules import is_blocked_domain, is_job_candidate, is_expiry_valid, canonical_url
from src.telegram_notifier import send_excel_to_topic
from src.checkpoint import get_search_since, build_checkpoint_updates

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)
CLOSED_MARKERS = ["no longer accepting", "position filled", "job closed", "bewerbungsfrist abgelaufen", "stelle besetzt", "nicht mehr verfügbar"]

def build_row(job: Dict, now: str) -> List[str]:
    base = [
        job.get("published_datetime") or "", job.get("job_title") or "",
        job.get("company") or "Unverified", job.get("location") or "Unverified",
        job.get("category") or "MEDICAL EQUIPMENT", job.get("salary") or "Not specified",
        job.get("published_date") or "unknown", job.get("job_url") or "",
        job.get("required_skills") or "", job.get("experience") or "Not specified",
        job.get("german_level") or "Not specified", job.get("english_level") or "Not specified",
        job.get("job_status") or "Unknown", now, now,
    ]
    extra = [
        job.get("verified_company") or "", job.get("actual_country") or "", job.get("city") or "",
        job.get("official_job_url") or job.get("job_url") or "", job.get("source_type") or "",
        job.get("job_family") or "", job.get("seniority") or "Unknown",
        job.get("visa_sponsorship") or "Unknown", job.get("verification_date") or now,
        job.get("application_status") or "Not Applied", str(job.get("candidate_match_score", 0)),
        job.get("verification_notes") or "", job.get("verification_status") or "VERIFIED",
        job.get("llm_model") or "",
    ]
    return base + extra

def build_review_row(job, now):
    return build_row(job, now) + [job.get("review_reason") or "Insufficient evidence", "Pending"]

def _is_transient_llm_review(job):
    reason = str(job.get("review_reason") or "").lower()
    return any(marker in reason for marker in (
        "all configured free models", "openrouter per-run request budget",
        "openrouter daily request budget", "openrouter key unavailable",
        "verification skipped", "rate-limited", "unavailable"
    ))

def main():
    reset_run_stats()
    now = datetime.now(timezone.utc)
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")
    tehran = datetime.now(ZoneInfo("Asia/Tehran"))
    tehran_date, tehran_str = tehran.strftime("%Y-%m-%d"), tehran.strftime("%Y-%m-%d %H:%M:%S")
    sheets, firecrawl = SheetsManager(), FirecrawlClient()
    meta = sheets.get_meta_state()
    try:
        daily_used = int(meta.get("openrouter_requests_today", "0")) if meta.get("openrouter_budget_date_tehran") == tehran_date else 0
    except ValueError:
        daily_used = 0
    set_request_limit(max(0, OPENROUTER_MAX_REQUESTS_PER_DAY - daily_used))
    if meta.get("disabled_models_tehran_date") == tehran_date:
        RUN_STATS["disabled_models"] = [x for x in meta.get("disabled_models_today", "").split(",") if x]
    since = get_search_since(meta, tehran.date(), INITIAL_START_DATE, overlap_days=2)
    now_iso = datetime.now(timezone.utc).isoformat()

    # Migrate the 19 candidates from the last completed discovery run once.
    # The previous run completed all seven searches; its URLs were retained in REVIEW QUEUE.
    migrated = sheets.seed_legacy_review_queue(since)
    if migrated and meta.get("last_search_failures", "0") == "0" and int(meta.get("last_search_calls", "0") or 0) > 0:
        for query in SEARCH_QUERIES:
            sheets.persist_search_results(query, since, [])
        log.info("Migrated %d existing review URLs and restored completed-query checkpoints.", migrated)

    query_states = sheets.get_query_states(since)
    query_failures = 0
    queries_completed = 0
    for query in SEARCH_QUERIES:
        qkey = sheets._query_key(query, since)
        state = query_states.get(qkey)
        if state and len(state) > 3 and state[3] == "SEARCHED":
            queries_completed += 1
            continue
        results = firecrawl.search_jobs(query, since)
        if results is None:
            query_failures += 1
            log.error("Search failed for query; it remains pending for the next run: %s", query[:90])
            continue
        # Persist every result before any scrape or LLM request. A later run consumes this queue.
        sheets.persist_search_results(query, since, results)
        queries_completed += 1

    existing = sheets.get_existing_urls()
    review_seen = sheets.get_review_urls()
    new_rows, review_rows, buckets = [], [], {}
    verified = reviewed = processed = scrape_count = 0
    analysis_incomplete = False
    pending = sheets.get_queue_rows(since, now_iso)
    for item in pending[:MAX_CANDIDATES_PER_RUN]:
        row_num = item["row_num"]
        url = str(item.get("URL") or "").strip()
        key = canonical_url(url)
        if not url or not firecrawl.is_http_url(url) or is_blocked_domain(url) or key in existing:
            sheets.update_queue_row(row_num, {"Status": "SKIPPED", "Last Error": "Invalid, blocked, or already verified URL."})
            continue
        candidate = {"title": item.get("Title", ""), "description": item.get("Snippet", "")}
        if not is_job_candidate(candidate, url):
            sheets.update_queue_row(row_num, {"Status": "REJECTED", "Last Error": "No deterministic job signal."})
            continue

        content = str(item.get("Content") or item.get("Snippet") or "")
        title = str(item.get("Title") or "").strip()
        if len(content.strip()) < 450 and item.get("Status") == "DISCOVERED" and scrape_count < MAX_NEW_SCRAPES_PER_RUN:
            page = firecrawl.scrape_job_page(url)
            scrape_count += 1
            if len(page.strip()) > len(content.strip()):
                content = page
            # Cache the scrape result before making any paid/quota-limited LLM request.
            sheets.update_queue_row(row_num, {"Content": content[:12000], "Status": "SCRAPED",
                                               "Attempts": str(int(item.get("Attempts") or 0))})
        elif len(content.strip()) < 450:
            continue

        if any(marker in content.lower() for marker in CLOSED_MARKERS):
            sheets.update_queue_row(row_num, {"Status": "REJECTED", "Last Error": "Closed vacancy marker found."})
            continue

        attempts = int(item.get("Attempts") or 0) + 1
        retry_after = (datetime.now(timezone.utc) + timedelta(hours=8)).isoformat()
        sheets.update_queue_row(row_num, {"Status": "LLM_IN_PROGRESS", "Attempts": str(attempts),
                                           "Retry After UTC": retry_after, "Last Error": ""})
        job = extract_job_data(title, url, content)
        processed += 1
        if not job:
            sheets.update_queue_row(row_num, {"Status": "REJECTED", "Retry After UTC": "",
                                               "Result JSON": json.dumps({"decision": "REJECTED"})})
            continue
        if _is_transient_llm_review(job):
            analysis_incomplete = True
            sheets.update_queue_row(row_num, {"Status": "RETRY_LATER", "Retry After UTC": retry_after,
                                               "Last Error": job.get("review_reason", "Temporary LLM failure")})
            # Keep an existing Review row visible; do not add duplicate review rows.
            if key not in review_seen:
                review_rows.append(build_review_row(job, now_str))
                review_seen.add(key)
            reviewed += 1
            continue

        result_json = json.dumps(job, ensure_ascii=False)
        if job.get("verification_status") != "VERIFIED":
            sheets.update_queue_row(row_num, {"Status": "REVIEW_FINAL", "Retry After UTC": "",
                                               "Result JSON": result_json, "Last Error": job.get("review_reason", "")})
            if key not in review_seen:
                review_rows.append(build_review_row(job, now_str))
                review_seen.add(key)
            reviewed += 1
            continue
        if str(job.get("actual_country", "")).lower() not in ("germany", "de", "deutschland"):
            job["review_reason"] = "Country is not explicitly verified as Germany."
            sheets.update_queue_row(row_num, {"Status": "REVIEW_FINAL", "Retry After UTC": "",
                                               "Result JSON": json.dumps(job, ensure_ascii=False),
                                               "Last Error": job["review_reason"]})
            if key not in review_seen:
                review_rows.append(build_review_row(job, now_str))
                review_seen.add(key)
            reviewed += 1
            continue
        if job.get("job_status", "").lower() == "expired" or not is_expiry_valid(job.get("expiration_date", "unknown")):
            sheets.update_queue_row(row_num, {"Status": "REJECTED", "Retry After UTC": "",
                                               "Result JSON": result_json, "Last Error": "Expired vacancy."})
            continue
        link_state = firecrawl.check_url_active(url)
        if link_state == "Expired":
            sheets.update_queue_row(row_num, {"Status": "REJECTED", "Retry After UTC": "",
                                               "Result JSON": result_json, "Last Error": "URL returned expired status."})
            continue
        if link_state == "Unknown":
            job["job_status"] = "Unknown"
            job["verification_notes"] = (job.get("verification_notes", "") + " HEAD status inconclusive.").strip()
        sheets.mark_review_promoted(url)
        row = build_row(job, now_str)
        new_rows.append(row)
        buckets.setdefault(job["category"], []).append(row)
        existing.add(key)
        sheets.update_queue_row(row_num, {"Status": "VERIFIED", "Retry After UTC": "",
                                           "Result JSON": json.dumps(job, ensure_ascii=False), "Last Error": ""})
        verified += 1

    # A backfill advances only after every query is durably SEARCHED and no queue item remains retryable.
    remaining = sheets.get_queue_rows(since, datetime.now(timezone.utc).isoformat(), include_not_due=True)
    all_queries_done = all((sheets._query_key(q, since) in sheets.get_query_states(since)) for q in SEARCH_QUERIES)
    queue_drained = len(remaining) == 0
    search_complete = (query_failures == 0 and queries_completed == len(SEARCH_QUERIES)
                       and all_queries_done and queue_drained and not analysis_incomplete)
    checkpoint_updates = build_checkpoint_updates(meta, tehran.date(), search_complete)
    sheets.update_meta_state({
        "next_query_index": "0",
        "resume_since_date": tehran_date if search_complete else (meta.get("resume_since_date") or since),
        "last_run_tehran": tehran_str,
        "last_search_calls": str(firecrawl.stats["search_calls"]),
        "last_scrape_calls": str(firecrawl.stats["scrape_calls"]),
        "last_candidates": str(len(pending)), "last_verified": str(verified), "last_review": str(reviewed),
        "last_firecrawl_errors": str(firecrawl.stats["errors"]),
        "last_firecrawl_active_base": str(firecrawl.active_base or "unknown"),
        "last_search_failures": str(query_failures),
        "last_analysis_incomplete": str(analysis_incomplete).lower(),
        "last_queue_pending": str(len(remaining)),
        **checkpoint_updates,
        "last_openrouter_requests": str(RUN_STATS["requests"]),
        "last_openrouter_fallback_requests": str(RUN_STATS["fallback_requests"]),
        "last_openrouter_prompt_tokens": str(RUN_STATS["prompt_tokens"]),
        "last_openrouter_completion_tokens": str(RUN_STATS["completion_tokens"]),
        "last_openrouter_total_tokens": str(RUN_STATS["total_tokens"]),
        "last_openrouter_models": ",".join(dict.fromkeys(RUN_STATS["models"])),
        "last_openrouter_disabled_models": ",".join(dict.fromkeys(RUN_STATS["disabled_models"])),
        "last_openrouter_rate_limited_models": ",".join(dict.fromkeys(RUN_STATS["rate_limited_models"])),
        "last_openrouter_failed_models": ",".join(dict.fromkeys(RUN_STATS["failed_models"])),
        "last_openrouter_request_limit": str(RUN_STATS["request_limit"]),
        "disabled_models_tehran_date": tehran_date,
        "disabled_models_today": ",".join(dict.fromkeys(RUN_STATS["disabled_models"])),
        "openrouter_budget_date_tehran": tehran_date,
        "openrouter_requests_today": str(daily_used + RUN_STATS["requests"]),
    })
    if review_rows:
        sheets.insert_review_rows(review_rows)
    if not new_rows and not review_rows:
        log.info("No new verified/review rows; Telegram delivery skipped. pending=%d firecrawl=%s", len(remaining), firecrawl.stats)
        return
    sheets.insert_jobs_top("ALL JOBS", new_rows)
    for category, rows in buckets.items():
        sheets.insert_jobs_top(category, rows)
    xlsx = f"exports/Job_Seeking_in_Germany_{tehran_date}.xlsx"
    sheets.export_all_sheets_to_xlsx(xlsx)
    models_used = ",".join(dict.fromkeys(RUN_STATS["models"])) or "none"
    caption = (f"Germany MedTech Job Intelligence\nDate (Tehran): {tehran_str}\nVerified new jobs: {verified}\n"
               f"Needs review: {reviewed}\nQueue pending: {len(remaining)}\n"
               f"Firecrawl search/scrape: {firecrawl.stats['search_calls']}/{firecrawl.stats['scrape_calls']}\n"
               f"OpenRouter calls/tokens: {RUN_STATS['requests']}/{RUN_STATS['total_tokens']}\nModels: {models_used}")
    send_excel_to_topic(xlsx, caption)

if __name__ == "__main__":
    main()
