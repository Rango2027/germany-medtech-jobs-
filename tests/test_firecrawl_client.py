from src import firecrawl_client as module


def test_firecrawl_defaults_to_v2():
    from src.config import FIRECRAWL_BASE_URL
    assert FIRECRAWL_BASE_URL.endswith("/v2")


def test_scrape_403_does_not_retry_obsolete_api_version(monkeypatch):
    monkeypatch.setattr(module, "FIRECRAWL_API_KEY", "test-key")
    monkeypatch.setattr(module, "FIRECRAWL_BASE_URL", "https://api.firecrawl.dev/v2")
    client = module.FirecrawlClient()
    calls = []

    class Response:
        status_code = 403
        headers = {}

    def fake_post(url, **kwargs):
        calls.append(url)
        return Response()

    monkeypatch.setattr(module.requests, "post", fake_post)
    assert client.scrape_job_page("https://www.linkedin.com/jobs/view/123") == ""
    assert calls == ["https://api.firecrawl.dev/v2/scrape"]
    assert client.stats["scrape_calls"] == 1
