import time
from typing import Dict, List
import requests
from src.config import FIRECRAWL_API_KEY, FIRECRAWL_BASE_URL, MAX_RESULTS_PER_QUERY


class FirecrawlClient:
    def __init__(self):
        if not FIRECRAWL_API_KEY:
            raise ValueError("FIRECRAWL_API_KEY is missing in environment secrets.")
        self.headers = {
            "Authorization": f"Bearer {FIRECRAWL_API_KEY}",
            "Content-Type": "application/json",
        }
        base = FIRECRAWL_BASE_URL.rstrip("/")
        if base.endswith("/v1"):
            self.base_urls = [base, base[:-3] + "/v2"]
        elif base.endswith("/v2"):
            self.base_urls = [base, base[:-3] + "/v1"]
        else:
            self.base_urls = [f"{base}/v2", f"{base}/v1"]

    def search_jobs(self, query: str, since_date: str) -> List[Dict]:
        payload = {
            "query": f"{query} job posting after:{since_date}",
            "limit": MAX_RESULTS_PER_QUERY,
            "lang": "en",
            "country": "DE",
        }

        for base_url in self.base_urls:
            url = f"{base_url}/search"
            try:
                resp = requests.post(url, headers=self.headers, json=payload, timeout=45)
                if resp.status_code == 410:
                    print(f"[WARN] Endpoint gone ({url}), trying next API version...")
                    continue
                if resp.status_code == 429:
                    time.sleep(10)
                    return []
                resp.raise_for_status()
                data = resp.json()
                if isinstance(data, dict):
                    if isinstance(data.get("data"), list):
                        return data["data"]
                    inner = data.get("data") or {}
                    if isinstance(inner, dict) and isinstance(inner.get("web"), list):
                        return inner["web"]
                return []
            except Exception as e:
                print(f"[ERROR] Firecrawl search failed on {url} for '{query}': {e}")

        return []

    def scrape_job_page(self, job_url: str) -> str:
        payload = {
            "url": job_url,
            "formats": ["markdown"],
            "onlyMainContent": True,
        }

        for base_url in self.base_urls:
            url = f"{base_url}/scrape"
            try:
                resp = requests.post(url, headers=self.headers, json=payload, timeout=45)
                if resp.status_code == 410:
                    continue
                if resp.status_code == 429:
                    time.sleep(10)
                    return ""
                resp.raise_for_status()
                data = resp.json().get("data") or {}
                return data.get("markdown") or ""
            except Exception as e:
                print(f"[WARN] Firecrawl scrape failed on {url} for {job_url}: {e}")

        return ""

    @staticmethod
    def check_url_active(job_url: str) -> str:
        try:
            resp = requests.head(job_url, allow_redirects=True, timeout=10)
            if resp.status_code in (404, 410):
                return "Expired"
            if resp.status_code == 200:
                return "Active"
            return "Unknown"
        except Exception:
            return "Unknown"
