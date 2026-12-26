import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, List
from urllib.parse import urlparse
from zoneinfo import ZoneInfo
from src.config import INITIAL_START_DATE, MAX_NEW_SCRAPES_PER_RUN, MAX_CANDIDATES_PER_RUN, MIN_DAYS_BEFORE_EXPIRY, MIN_FIXED_EXPIRY_DATE, SEARCH_QUERIES
from src.firecrawl_client import FirecrawlClient
from src.llm_extractor import extract_job_data
from src.sheets_manager import SheetsManager, canonical_url
from src.telegram_notifier import send_excel_to_topic

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger(__name__)
CLOSED_MARKERS = ["no longer accepting", "position filled", "job closed", "bewerbungsfrist abgelaufen", "stelle besetzt", "nicht mehr verfügbar"]
BLOCKED_DOMAINS = ("facebook.com", "instagram.com", "x.com", "twitter.com", "wikipedia.org")
JOB_SIGNALS = ("job", "career", "vacancy", "apply", "bewerbung", "stellenangebot", "servicetechniker", "field service", "engineer", "technician", "specialist", "medizintechniker", "entwickler", "ingenieur")

def is_blocked_domain(url):
    host = (urlparse(url).hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in BLOCKED_DOMAINS)

def is_job_candidate(item, url):
    title = str(item.get("title") or "").lower()
    text = str(item.get("description") or item.get("markdown") or "").lower()
    path = (urlparse(url).path or "").lower()
    evidence = title + " " + text[:1200] + " " + path
    return any(word in evidence for word in JOB_SIGNALS)

def is_expiry_valid(value):
    if not value or value.lower() in ("unknown", "not specified", "none"):
        return True
    try:
        expiry = datetime.strptime(value[:10], "%Y-%m-%d").date()
        today = datetime.now(timezone.utc).date()
        fixed = datetime.strptime(MIN_FIXED_EXPIRY_DATE, "%Y-%m-%d").date()
        return expiry >= fixed and (expiry - today).days >= MIN_DAYS_BEFORE_EXPIRY
    except ValueError:
        return True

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
        job.get("verification_notes") or "",
    ]
    return base + extra

def build_review_row(job, now):
    return build_row(job, now) + [job.get("review_reason") or "Insufficient evidence", "Pending"]

def main():
    now = datetime.now(timezone.utc)
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")
    tehran = datetime.now(ZoneInfo("Asia/Tehran"))
    tehran_date, tehran_str = tehran.strftime("%Y-%m-%d"), tehran.strftime("%Y-%m-%d %H:%M:%S")
    sheets, firecrawl = SheetsManager(), FirecrawlClient()
    meta = sheets.get_meta_state()
    try:
        start = int(meta.get("next_query_index", "0")) % len(SEARCH_QUERIES)
    except (ValueError, ZeroDivisionError):
        start = 0
    saved = meta.get("resume_since_date") or sheets.get_latest_seen_date() or INITIAL_START_DATE
    try:
        saved_date = datetime.strptime(saved[:10], "%Y-%m-%d").date()
        since = min(saved_date, now.date() - timedelta(days=14)).isoformat()
    except ValueError:
        since = (now.date() - timedelta(days=30)).isoformat()

    existing = sheets.get_existing_urls()
    seen = set()
    review_seen = sheets.get_review_urls()
    new_rows, review_rows, buckets = [], [], {}
    candidates = verified = reviewed = scrape_count = 0
    next_index = start
    ordered = SEARCH_QUERIES[start:] + SEARCH_QUERIES[:start]

    for offset, query in enumerate(ordered):
        index = (start + offset) % len(SEARCH_QUERIES)
        next_index = (index + 1) % len(SEARCH_QUERIES)
        results = firecrawl.search_jobs(query, since)
        log.info("Search query %d/%d returned %d hits", offset + 1, len(ordered), len(results))
        for item in results:
            if candidates >= MAX_CANDIDATES_PER_RUN:
                break
            url = str(item.get("url") or "").strip()
            if not url or not firecrawl.is_http_url(url) or is_blocked_domain(url):
                continue
            key = canonical_url(url)
            if key in existing or key in seen or key in review_seen or not is_job_candidate(item, url):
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
            seen.add(key)
            if job.get("verification_status") != "VERIFIED":
                if key not in review_seen:
                    review_rows.append(build_review_row(job, now_str))
                    review_seen.add(key)
                reviewed += 1
                continue
            if str(job.get("actual_country", "")).lower() not in ("germany", "de", "deutschland"):
                job["review_reason"] = "Country is not explicitly verified as Germany."
                review_rows.append(build_review_row(job, now_str))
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
            row = build_row(job, now_str)
            new_rows.append(row)
            buckets.setdefault(job["category"], []).append(row)
            existing.add(key)
            verified += 1
        if candidates >= MAX_CANDIDATES_PER_RUN:
            break

    sheets.update_meta_state({
        "next_query_index": str(next_index), "resume_since_date": since, "last_run_tehran": tehran_str,
        "last_search_calls": str(firecrawl.stats["search_calls"]), "last_scrape_calls": str(firecrawl.stats["scrape_calls"]),
        "last_candidates": str(candidates), "last_verified": str(verified), "last_review": str(reviewed),
        "last_firecrawl_errors": str(firecrawl.stats["errors"]),
    })
    if review_rows:
        sheets.insert_review_rows(review_rows)
    if not new_rows:
        log.info("No verified jobs. review=%d stats=%s", reviewed, firecrawl.stats)
        return
    sheets.insert_jobs_top("ALL JOBS", new_rows)
    for category, rows in buckets.items():
        sheets.insert_jobs_top(category, rows)
    xlsx = f"exports/Job_Seeking_in_Germany_{tehran_date}.xlsx"
    sheets.export_all_sheets_to_xlsx(xlsx)
    caption = (f"Germany MedTech Job Intelligence\nDate (Tehran): {tehran_str}\nVerified new jobs: {verified}\n"
               f"Needs review: {reviewed}\nFirecrawl search/scrape: {firecrawl.stats['search_calls']}/{firecrawl.stats['scrape_calls']}")
    send_excel_to_topic(xlsx, caption)

if __name__ == "__main__":
    main()
