import logging
import time
from typing import Dict, List, Optional
import requests
from src.config import FIRECRAWL_API_KEY, FIRECRAWL_BASE_URL, MAX_RESULTS_PER_QUERY, REQUEST_TIMEOUT

log = logging.getLogger(__name__)

class FirecrawlClient:
    def __init__(self):
        if not FIRECRAWL_API_KEY:
            raise ValueError("FIRECRAWL_API_KEY is missing.")
        self.headers = {"Authorization": f"Bearer {FIRECRAWL_API_KEY}", "Content-Type": "application/json"}
        base = FIRECRAWL_BASE_URL.rstrip("/")
        if base.endswith("/v1"):
            self.base_urls = [base, base[:-3] + "/v2"]
        elif base.endswith("/v2"):
            self.base_urls = [base, base[:-3] + "/v1"]
        else:
            self.base_urls = [base + "/v2", base + "/v1"]
        self.active_base = None
        self.stats = {"search_calls": 0, "scrape_calls": 0, "rate_limits": 0, "errors": 0, "search_failures": 0}

    def _ordered_bases(self):
        if self.active_base:
            return [self.active_base] + [base for base in self.base_urls if base != self.active_base]
        return list(self.base_urls)

    def _remember_base(self, base):
        self.active_base = base
        self.base_urls = [base] + [item for item in self.base_urls if item != base]

    def _post(self, url, payload):
        for attempt in range(2):
            response = requests.post(url, headers=self.headers, json=payload, timeout=REQUEST_TIMEOUT)
            if response.status_code == 429:
                self.stats["rate_limits"] += 1
                if attempt == 0:
                    try:
                        time.sleep(min(max(float(response.headers.get("Retry-After", "3")), 1), 8))
                    except ValueError:
                        time.sleep(3)
                    continue
            return response
        return response

    def search_jobs(self, query: str, since_date: str) -> Optional[List[Dict]]:
        payload = {"query": f"{query} job OR careers OR vacancy after:{since_date}", "limit": MAX_RESULTS_PER_QUERY, "lang": "en", "country": "DE"}
        for base in self._ordered_bases():
            self.stats["search_calls"] += 1
            try:
                response = self._post(base + "/search", payload)
                if response.status_code == 410:
                    continue
                if response.status_code in (400, 401, 403, 404):
                    self.stats["errors"] += 1
                    self.stats["search_failures"] += 1
                    log.warning("Firecrawl search endpoint rejected request: HTTP %s", response.status_code)
                    return None
                response.raise_for_status()
                self._remember_base(base)
                body = response.json()
                data = body.get("data", body) if isinstance(body, dict) else {}
                if isinstance(data, list):
                    return data
                if isinstance(data, dict):
                    for key in ("web", "results"):
                        if isinstance(data.get(key), list):
                            return data[key]
                return []
            except (requests.RequestException, ValueError, TypeError) as exc:
                self.stats["errors"] += 1
                log.warning("Firecrawl search failed: %s", exc)
        self.stats["search_failures"] += 1
        return None

    def scrape_job_page(self, url: str) -> str:
        payload = {"url": url, "formats": ["markdown"], "onlyMainContent": True}
        for base in self._ordered_bases():
            self.stats["scrape_calls"] += 1
            try:
                response = self._post(base + "/scrape", payload)
                if response.status_code == 410:
                    continue
                if response.status_code in (400, 401, 403, 404):
                    self.stats["errors"] += 1
                    log.warning("Firecrawl could not scrape %s: HTTP %s; not retrying another API version.", url, response.status_code)
                    return ""
                response.raise_for_status()
                self._remember_base(base)
                data = response.json().get("data") or {}
                return data.get("markdown") or data.get("content") or ""
            except (requests.RequestException, ValueError, TypeError) as exc:
                self.stats["errors"] += 1
                log.warning("Firecrawl scrape failed for %s: %s", url, exc)
        return ""

    @staticmethod
    def check_url_active(url: str) -> str:
        try:
            response = requests.head(url, allow_redirects=True, timeout=10, headers={"User-Agent": "Mozilla/5.0 (compatible; JobVerifier/1.0)"})
            if response.status_code in (404, 410):
                return "Expired"
            if 200 <= response.status_code < 400:
                return "Active"
            return "Unknown"
        except requests.RequestException:
            return "Unknown"

    @staticmethod
    def is_http_url(url: str) -> bool:
        from urllib.parse import urlparse
        try:
            p = urlparse(url)
            return p.scheme in ("http", "https") and bool(p.hostname)
        except ValueError:
            return False
