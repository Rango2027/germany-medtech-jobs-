from datetime import datetime, timezone
from typing import Dict, List
from zoneinfo import ZoneInfo
from src.config import (
    INITIAL_START_DATE,
    MAX_NEW_SCRAPES_PER_RUN,
    MIN_DAYS_BEFORE_EXPIRY,
    MIN_FIXED_EXPIRY_DATE,
    SEARCH_QUERIES,
)
from src.firecrawl_client import FirecrawlClient
from src.llm_extractor import extract_job_data
from src.sheets_manager import SheetsManager
from src.telegram_notifier import send_excel_to_topic

CLOSED_MARKERS = [
    "no longer accepting",
    "position filled",
    "job closed",
    "bewerbungsfrist abgelaufen",
    "stelle besetzt",
    "nicht mehr verfügbar",
]


def is_expiry_valid(expiry_date_str: str) -> bool:
    if not expiry_date_str or expiry_date_str.strip().lower() in ("unknown", "not specified", "none", ""):
        return True
    try:
        exp = datetime.strptime(expiry_date_str[:10], "%Y-%m-%d").date()
        today = datetime.now(timezone.utc).date()
        min_fixed = datetime.strptime(MIN_FIXED_EXPIRY_DATE, "%Y-%m-%d").date()
        if exp < min_fixed:
            return False
        if (exp - today).days < MIN_DAYS_BEFORE_EXPIRY:
            return False
        return True
    except Exception:
        return True


def build_row(job: Dict, now_str: str) -> List[str]:
    return [
        job["published_datetime"],
        job["job_title"],
        job["company"],
        job["location"],
        job["category"],
        job["salary"],
        job["published_date"],
        job["job_url"],
        job["required_skills"],
        job["experience"],
        job["german_level"],
        job["english_level"],
        job["job_status"],
        now_str,
        now_str,
    ]


def main():
    now_utc_str = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    tehran_now = datetime.now(ZoneInfo("Asia/Tehran"))
    tehran_date_str = tehran_now.strftime("%Y-%m-%d")
    tehran_dt_str = tehran_now.strftime("%Y-%m-%d %H:%M:%S")

    sheets = SheetsManager()
    firecrawl = FirecrawlClient()

    existing_urls = sheets.get_existing_urls()
    latest_date = sheets.get_latest_seen_date()
    since_date = latest_date if latest_date else INITIAL_START_DATE
    print(f"[INFO] Searching jobs since: {since_date}")

    all_new_rows: List[List[str]] = []
    category_buckets: Dict[str, List[List[str]]] = {}
    scraped_count = 0

    for query in SEARCH_QUERIES:
        results = firecrawl.search_jobs(query, since_date)
        for item in results:
            url = (item.get("url") or "").strip()
            if not url:
                continue
            url_key = url.lower()
            if url_key in existing_urls:
                continue

            if firecrawl.check_url_active(url) == "Expired":
                continue

            markdown = item.get("markdown") or item.get("description") or ""
            if len(markdown) < 200:
                if scraped_count >= MAX_NEW_SCRAPES_PER_RUN:
                    print("[INFO] Reached per-run scrape cap; remaining items resume next run.")
                    break
                markdown = firecrawl.scrape_job_page(url) or markdown
                scraped_count += 1

            low_text = markdown.lower()
            if any(marker in low_text for marker in CLOSED_MARKERS):
                continue

            title = item.get("title") or ""
            job = extract_job_data(title, url, markdown)
            if not job:
                continue
            if job["job_status"].strip().lower() == "expired":
                continue
            if not is_expiry_valid(job.get("expiration_date", "")):
                continue

            row = build_row(job, now_utc_str)
            existing_urls.add(url_key)
            all_new_rows.append(row)
            category_buckets.setdefault(job["category"], []).append(row)

    sheets.insert_jobs_top("ALL JOBS", all_new_rows)
    for cat_name, rows in category_buckets.items():
        sheets.insert_jobs_top(cat_name, rows)

    print(f"[DONE] Inserted {len(all_new_rows)} active unique jobs (scraped {scraped_count} pages).")

    # خروجی گرفتن از کل گوگل شیت به صورت فایل اکسل و ارسال به تاپیک مشخص در تلگرام
    xlsx_path = f"exports/Job_Seeking_in_Germany_{tehran_date_str}.xlsx"
    sheets.export_all_sheets_to_xlsx(xlsx_path)

    caption = (
        f"Job Seeking in Germany (Full Sheet)\n"
        f"Date & Time (Tehran): {tehran_dt_str}\n"
        f"New Active Jobs Added: {len(all_new_rows)}"
    )
    send_excel_to_topic(xlsx_path, caption)


if __name__ == "__main__":
    main()
