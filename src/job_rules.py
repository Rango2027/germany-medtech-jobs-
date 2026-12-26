from datetime import datetime, timezone
from urllib.parse import urlparse, urlsplit, urlunsplit
import re
from src.config import MIN_DAYS_BEFORE_EXPIRY, MIN_FIXED_EXPIRY_DATE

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

def canonical_url(url):
    try:
        p = urlsplit((url or "").strip())
        host = (p.hostname or "").lower()
        if host.startswith("www."):
            host = host[4:]
        path = re.sub(r"/+$", "", p.path) or "/"
        return urlunsplit((p.scheme.lower(), host, path, "", "")).lower()
    except ValueError:
        return (url or "").strip().lower()
