import time
import requests
from typing import Dict, List
from src.config import FIRECRAWL_API_KEY, FIRECRAWL_BASE_URL, MAX_RESULTS_PER_QUERY


class FirecrawlClient:
    def __init__(self):
        if not FIRECRAWL_API_KEY:
            raise ValueError("FIRECRAWL_API_KEY is missing in environment secrets.")
        self.headers = {
            "Authorization": f"Bearer {FIRECRAWL_API_KEY}",
            "Content-Type": "application/json",
        }

    def search_jobs(self, query: str, since_date: str) -> List[Dict]:
        """جستجوی سبک بدون اسکرپ خودکار برای حفظ کردیت."""
        url = f"{FIRECRAWL_BASE_URL}/search"
        payload = {
            "query": f"{query} job posting after:{since_date}",
            "limit": MAX_RESULTS_PER_QUERY,
            "lang": "en",
            "country": "DE",
        }
        try:
            resp = requests.post(url, headers=self.headers, json=payload, timeout=45)
            if resp.status_code == 429:
                time.sleep(10)
                return []
            resp.raise_for_status()
            return resp.json().get("data", [])
        except Exception as e:
            print(f"[ERROR] Firecrawl search failed for '{query}': {e}")
            return []

    def scrape_job_page(self, job_url: str) -> str:
        """استخراج متن آگهی فقط برای لینک‌های جدید و زنده."""
        url = f"{FIRECRAWL_BASE_URL}/scrape"
        payload = {
            "url": job_url,
            "formats": ["markdown"],
            "onlyMainContent": True,
        }
        try:
            resp = requests.post(url, headers=self.headers, json=payload, timeout=45)
            if resp.status_code == 429:
                time.sleep(10)
                return ""
            resp.raise_for_status()
            return resp.json().get("data", {}).get("markdown", "")
        except Exception as e:
            print(f"[WARN] Firecrawl scrape failed for {job_url}: {e}")
            return ""

    @staticmethod
    def check_url_active(job_url: str) -> str:
        """بررسی رایگان وضعیت لینک قبل از مصرف کردیت و توکن."""
        try:
            resp = requests.head(job_url, allow_redirects=True, timeout=10)
            if resp.status_code in (404, 410):
                return "Expired"
            if resp.status_code == 200:
                return "Active"
            return "Unknown"
        except Exception:
            return "Unknown"
