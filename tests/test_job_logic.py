from src.main import is_blocked_domain, is_job_candidate, is_expiry_valid
from src.sheets_manager import canonical_url

def test_blocked_domains():
    assert is_blocked_domain("https://www.facebook.com/company/post")
    assert is_blocked_domain("https://en.wikipedia.org/wiki/Medical_device")

def test_job_candidate_signal():
    assert is_job_candidate({"title": "Field Service Engineer", "description": "Apply now"}, "https://example.de/jobs/123")
    assert not is_job_candidate({"title": "Meibomian gland dysfunction", "description": "Research article"}, "https://example.org/article")

def test_url_canonicalization():
    assert canonical_url("https://www.example.com/jobs/123/?utm_source=x#apply") == "https://example.com/jobs/123"

def test_unknown_expiry_is_not_rejected():
    assert is_expiry_valid("unknown")
