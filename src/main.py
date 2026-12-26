import logging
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

def main():
    reset_run_stats()
    now = datetime.now(timezone.utc)
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")
    tehran = datetime.now(ZoneInfo("Asia/Tehran"))
    tehran_date, tehran_str = tehran.strftime("%Y-%m-%d"), tehran.strftime("%Y-%m-%d %H:%M:%S")
    sheets, firecrawl = SheetsManager(), FirecrawlClient()
    meta = sheets.get_meta_state()
    # Persist the free-tier request budget across repeated manual/scheduled runs
    # in the same Tehran calendar day; one account-wide daily allowance is shared.
    try:
        daily_used = int(meta.get("openrouter_requests_today", "0")) if meta.get("openrouter_budget_date_tehran") == tehran_date else 0
    except ValueError:
        daily_used = 0
    set_request_limit(max(0, OPENROUTER_MAX_REQUESTS_PER_DAY - daily_used))
    try:
        start = int(meta.get("next_query_index", "0")) % len(SEARCH_QUERIES)
    except (ValueError, ZeroDivisionError):
        start = 0
    # First optimized run always performs the requested historical backfill
    # from INITIAL_START_DATE. Later runs resume from the last successful
    # checkpoint with a two-day overlap to catch late-indexed vacancies.
    since = get_search_since(meta, tehran.date(), INITIAL_START_DATE, overlap_days=2)

    existing = sheets.get_existing_urls()
    seen, review_seen = set(), sheets.get_review_urls()
    new_rows, review_rows, buckets = [], [], {}
    candidates = verified = reviewed = scrape_count = 0
    query_failures = queries_completed = 0
    hit_candidate_cap = False
    analysis_incomplete = False
    next_index = start
    ordered = SEARCH_QUERIES[start:] + SEARCH_QUERIES[:start]

    for offset, query in enumerate(ordered):
        index = (start + offset) % len(SEARCH_QUERIES)
        next_index = (index + 1) % len(SEARCH_QUERIES)
        results = firecrawl.search_jobs(query, since)
        if results is None:
            query_failures += 1
            log.error("Search query %d/%d failed; checkpoint will not advance", offset + 1, len(ordered))
            continue
        queries_completed += 1
        log.info("Search query %d/%d returned %d hits", offset + 1, len(ordered), len(results))
        for item in results:
            if candidates >= MAX_CANDIDATES_PER_RUN:
                break
            url = str(item.get("url") or "").strip()
            if not url or not firecrawl.is_http_url(url) or is_blocked_domain(url):
                continue
            key = canonical_url(url)
            # Review-queue entries are rechecked on future runs; only ALL JOBS suppresses reprocessing.
            if key in existing or key in seen or not is_job_candidate(item, url):
                continue
            candidates += 1
            title = str(item.get("title") or "").strip()
            content = str(item.get("markdown") or item.get("description") or "")
            if len(content.strip()) < 450 and scrape_count < MAX_NEW_SCRAPES_PER_RUN:
                page = firecrawl.scrape_job_page(url)
                scrape_count += 1
                if len(page.strip()) > len(content.strip()):
                    content = page
            if any(marker in content.lower() for marker in CLOSED_MARKERS):
                continue
            job = extract_job_data(title, url, content)
            if not job:
                continue
            review_reason = str(job.get("review_reason") or "").lower()
            if any(marker in review_reason for marker in (
                "all configured free models", "all configured free models were unavailable",
                "openrouter per-run request budget exhausted", "openrouter daily request budget exhausted",
                "openrouter key unavailable", "verification skipped"
            )):
                analysis_incomplete = True
            seen.add(key)
            if job.get("verification_status") != "VERIFIED":
                if key not in review_seen:
                    review_rows.append(build_review_row(job, now_str))
                    review_seen.add(key)
                reviewed += 1
                continue
            if str(job.get("actual_country", "")).lower() not in ("germany", "de", "deutschland"):
                job["review_reason"] = "Country is not explicitly verified as Germany."
                if key not in review_seen:
                    review_rows.append(build_review_row(job, now_str))
                    review_seen.add(key)
                reviewed += 1
                continue
            if job.get("job_status", "").lower() == "expired" or not is_expiry_valid(job.get("expiration_date", "unknown")):
                continue
            link_state = firecrawl.check_url_active(url)
            if link_state == "Expired":
                continue
            if link_state == "Unknown":
                job["job_status"] = "Unknown"
                job["verification_notes"] = (job.get("verification_notes", "") + " HEAD status inconclusive.").strip()
            sheets.mark_review_promoted(url)
            row = build_row(job, now_str)
            new_rows.append(row)
            buckets.setdefault(job["category"], []).append(row)
            existing.add(key)
            verified += 1
        if candidates >= MAX_CANDIDATES_PER_RUN:
            hit_candidate_cap = True
            break

    search_complete = (query_failures == 0 and queries_completed == len(ordered)
                       and not hit_candidate_cap and not analysis_incomplete)
    checkpoint_updates = build_checkpoint_updates(meta, tehran.date(), search_complete)
    sheets.update_meta_state({
        "next_query_index": str(next_index),
        "resume_since_date": tehran_date if search_complete else (meta.get("resume_since_date") or since),
        "last_run_tehran": tehran_str,
        "last_search_calls": str(firecrawl.stats["search_calls"]), "last_scrape_calls": str(firecrawl.stats["scrape_calls"]),
        "last_candidates": str(candidates), "last_verified": str(verified), "last_review": str(reviewed),
        "last_firecrawl_errors": str(firecrawl.stats["errors"]),
        "last_firecrawl_active_base": str(firecrawl.active_base or "unknown"),
        "last_search_failures": str(query_failures),
        "last_analysis_incomplete": str(analysis_incomplete).lower(),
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
        "openrouter_budget_date_tehran": tehran_date,
        "openrouter_requests_today": str(daily_used + RUN_STATS["requests"]),
    })
    if review_rows:
        sheets.insert_review_rows(review_rows)
    if not new_rows and not review_rows:
        log.info("No new job reports found; Telegram delivery skipped. review=%d stats=%s", reviewed, firecrawl.stats)
        return

    sheets.insert_jobs_top("ALL JOBS", new_rows)
    for category, rows in buckets.items():
        sheets.insert_jobs_top(category, rows)

    # Send the complete current workbook when this run adds at least one new
    # verified job or a new review candidate. Never send an empty notification.
    xlsx = f"exports/Job_Seeking_in_Germany_{tehran_date}.xlsx"
    sheets.export_all_sheets_to_xlsx(xlsx)
    models_used = ",".join(dict.fromkeys(RUN_STATS["models"])) or "none"
    caption = (f"Germany MedTech Job Intelligence\nDate (Tehran): {tehran_str}\nVerified new jobs: {verified}\n"
               f"Needs review: {reviewed}\nFirecrawl search/scrape: {firecrawl.stats['search_calls']}/{firecrawl.stats['scrape_calls']}\n"
               f"OpenRouter calls/tokens: {RUN_STATS['requests']}/{RUN_STATS['total_tokens']}\nModels: {models_used}")
    send_excel_to_topic(xlsx, caption)

if __name__ == "__main__":
    main()
