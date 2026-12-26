import json
import logging
import re
from datetime import datetime, timezone
from urllib.parse import urlparse
import requests
from src.config import OPENROUTER_API_KEY, OPENROUTER_BASE_URL, OPENROUTER_FREE_MODELS, OPENROUTER_MAX_INPUT_CHARS, OPENROUTER_MAX_OUTPUT_TOKENS, OPENROUTER_MAX_REQUESTS_PER_DAY

log = logging.getLogger(__name__)
RUN_STATS = {"requests": 0, "fallback_requests": 0, "prompt_tokens": 0,
             "completion_tokens": 0, "total_tokens": 0, "models": [],
             "disabled_models": [], "rate_limited_models": [], "failed_models": [],
             "request_limit": OPENROUTER_MAX_REQUESTS_PER_DAY}

def reset_run_stats():
    RUN_STATS.update({"requests": 0, "fallback_requests": 0, "prompt_tokens": 0,
                      "completion_tokens": 0, "total_tokens": 0, "models": [],
                      "disabled_models": [], "rate_limited_models": [], "failed_models": [],
                      "request_limit": OPENROUTER_MAX_REQUESTS_PER_DAY})

def set_request_limit(limit):
    RUN_STATS["request_limit"] = max(0, int(limit))
VALID_CATEGORIES = ["MEDICAL EQUIPMENT", "DENTAL", "IMAGE PROCESSING & Computer Vision", "CARDIAC", "OPHTHALMIC"]
AGGREGATORS = ("indeed.", "stepstone.", "linkedin.", "glassdoor.", "jooble.", "adzuna.", "jobrapido.", "careerjet.")

def _clean(text):
    lines = [re.sub(r"\s+", " ", x).strip() for x in (text or "").splitlines()]
    return "\n".join(x for x in lines if len(x) > 2)[:OPENROUTER_MAX_INPUT_CHARS]

def _json_object(raw):
    raw = (raw or "").strip().replace(chr(96) * 3 + "json", "").replace(chr(96) * 3, "")
    try:
        obj = json.loads(raw)
        return obj if isinstance(obj, dict) else None
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", raw, re.S)
        if not match:
            return None
        try:
            obj = json.loads(match.group(0))
            return obj if isinstance(obj, dict) else None
        except json.JSONDecodeError:
            return None

def _source_type(url):
    host = (urlparse(url).hostname or "").lower()
    return "Aggregator" if any(x in host for x in AGGREGATORS) else "Employer/Other"

def _match_score(job):
    text = " ".join(str(job.get(k, "")) for k in ("job_title", "required_skills", "job_family", "category")).lower()
    groups = [
        (("dental", "zahn", "cbct", "panor", "intraoral", "dentaltechnik"), 25),
        (("service", "repair", "maintenance", "servicetechniker", "field service", "troubleshoot", "electronic troubleshooting"), 25),
        (("medical device", "medical equipment", "medizintechnik", "biomedical", "hospital equipment", "dental equipment", "dental unit", "cbct", "intraoral", "autoclave", "radiography"), 20),
        (("cardiac", "ecg", "ekg", "ophthalm", "oct"), 15),
        (("matlab", "opencv", "computer vision", "image processing", "dicom"), 15),
    ]
    return min(100, sum(points for words, points in groups if any(w in text for w in words)))

def _review_record(title, url, now, reason):
    return {
        "verification_status": "REVIEW", "review_reason": reason, "job_title": title[:150],
        "job_url": url, "company": "Unverified", "location": "Unverified",
        "category": "MEDICAL EQUIPMENT", "published_datetime": "", "published_date": "unknown",
        "salary": "Not specified", "expiration_date": "unknown", "required_skills": "",
        "experience": "Not specified", "german_level": "Not specified", "english_level": "Not specified",
        "job_status": "Unknown", "verified_company": "", "actual_country": "", "city": "",
        "official_job_url": url, "source_type": _source_type(url), "job_family": "Unclassified",
        "seniority": "Unknown", "visa_sponsorship": "Unknown", "verification_date": now,
        "application_status": "Needs Review", "candidate_match_score": 0, "verification_notes": reason,
    }

def extract_job_data(title, url, markdown_content):
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    if not OPENROUTER_API_KEY:
        return _review_record(title, url, now, "OpenRouter key unavailable; verification skipped.")
    prompt = f'''Verify a specific job posting for a Germany-focused medical technology job board.
A valid job is a specific vacancy, NOT an article, research paper, company homepage, product page,
Wikipedia page, social post, general career landing page or talent community.
Do not infer Germany from the search query or language. Country must be evidenced by page text/location.
Never invent company, city, dates, salary, skills, language levels, experience or visa support.
Classify by actual duties, not incidental keywords. If evidence is incomplete, use REVIEW.
Prioritize actual vacancy pages from the employer; distinguish employer career pages from aggregators.
Look for hands-on installation, maintenance, calibration, repair, troubleshooting, field service,
clinical applications, dental imaging/CBCT, intraoral radiography, autoclaves, OCT, ECG, DICOM,
MATLAB and computer-vision duties. Do not claim visa sponsorship unless the page explicitly says so.
Keep values concise; use unknown/Not specified rather than guessing.
Return strict JSON only with keys:
is_job_posting (boolean), confidence (0-100), verification_status (VERIFIED|REVIEW|REJECTED),
review_reason, job_title, company, country, city,
category (MEDICAL EQUIPMENT|DENTAL|IMAGE PROCESSING & Computer Vision|CARDIAC|OPHTHALMIC),
job_family (Service|Dental|Medical Imaging|Image Processing|Clinical Application|Technical Sales|Other),
salary, published_date (YYYY-MM-DD or unknown), published_time (HH:MM or unknown),
expiration_date (YYYY-MM-DD or unknown), required_skills, experience, german_level, english_level,
job_status (Active|Expired|Unknown), seniority, visa_sponsorship (Yes|No|Unknown),
official_job_url (URL or unknown), verification_notes.
Title: {title}
URL: {url}
Evidence:
{_clean(markdown_content)}
'''
    headers = {"Authorization": f"Bearer {OPENROUTER_API_KEY}", "Content-Type": "application/json",
               "HTTP-Referer": "https://github.com/Rango2027/germany-medtech-jobs-",
               "X-Title": "Germany MedTech Job Intelligence"}
    attempted_models = 0
    for model in OPENROUTER_FREE_MODELS:
        if model in RUN_STATS["disabled_models"]:
            continue
        if RUN_STATS["requests"] >= RUN_STATS["request_limit"]:
            return _review_record(title, url, now, "OpenRouter per-run request budget exhausted; queued for the next Tehran-day run.")
        try:
            if attempted_models > 0:
                RUN_STATS["fallback_requests"] += 1
            attempted_models += 1
            RUN_STATS["requests"] += 1
            RUN_STATS["models"].append(model)
            response = requests.post(OPENROUTER_BASE_URL + "/chat/completions", headers=headers,
                json={"model": model, "messages": [{"role": "user", "content": prompt}],
                      "temperature": 0, "max_tokens": OPENROUTER_MAX_OUTPUT_TOKENS}, timeout=35)
            if response.status_code == 429:
                RUN_STATS["rate_limited_models"].append(model)
                RUN_STATS["disabled_models"].append(model)
                log.warning("OpenRouter rate limit on %s; disabling this model for the rest of this run.", model)
                continue
            if response.status_code in (400, 401, 403, 404, 408, 502, 503, 504):
                RUN_STATS["failed_models"].append(model)
                RUN_STATS["disabled_models"].append(model)
                log.warning("Free model %s unavailable for this run: HTTP %s", model, response.status_code)
                continue
            response.raise_for_status()
            body = response.json()
            usage = body.get("usage") or {}
            for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                try:
                    RUN_STATS[key] += int(usage.get(key) or 0)
                except (TypeError, ValueError):
                    pass
            data = _json_object(body["choices"][0]["message"]["content"])
            if not data:
                RUN_STATS["failed_models"].append(model)
                RUN_STATS["disabled_models"].append(model)
                log.warning("Model %s returned invalid JSON; disabling it for the rest of this run.", model)
                continue
            required = ("is_job_posting", "confidence", "verification_status", "country", "company", "job_status")
            if any(key not in data for key in required) or not isinstance(data.get("is_job_posting"), bool):
                RUN_STATS["failed_models"].append(model)
                RUN_STATS["disabled_models"].append(model)
                log.warning("Model %s omitted required verification fields; disabling it for the rest of this run.", model)
                continue
            if data.get("is_job_posting") is False or str(data.get("verification_status", "")).upper() == "REJECTED":
                return None
            country = str(data.get("country") or "").strip()
            company = str(data.get("company") or "").strip()
            confidence = int(data.get("confidence") or 0)
            status = str(data.get("verification_status") or "REVIEW").upper()
            if status != "VERIFIED" or country.lower() not in ("germany", "de", "deutschland") or not company or confidence < 80:
                status = "REVIEW"
            category = str(data.get("category") or "MEDICAL EQUIPMENT")
            if category not in VALID_CATEGORIES:
                category = "MEDICAL EQUIPMENT"
            pub = str(data.get("published_date") or "unknown")
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", pub):
                pub = "unknown"
            tm = str(data.get("published_time") or "00:00")
            if not re.fullmatch(r"\d{2}:\d{2}", tm):
                tm = "00:00"
            expiry = str(data.get("expiration_date") or "unknown")
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", expiry):
                expiry = "unknown"
            job = {
                "verification_status": status, "review_reason": str(data.get("review_reason") or "")[:300],
                "job_title": str(data.get("job_title") or title)[:150], "company": company or "Unverified",
                "location": ", ".join(x for x in [str(data.get("city") or "").strip(), country] if x),
                "category": category, "salary": str(data.get("salary") or "Not specified")[:80],
                "published_date": pub, "published_datetime": f"{pub} {tm}:00" if pub != "unknown" else "",
                "expiration_date": expiry, "job_url": url,
                "required_skills": str(data.get("required_skills") or "")[:500],
                "experience": str(data.get("experience") or "Not specified")[:100],
                "german_level": str(data.get("german_level") or "Not specified")[:50],
                "english_level": str(data.get("english_level") or "Not specified")[:50],
                "job_status": str(data.get("job_status") or "Unknown").title(),
                "verified_company": company, "actual_country": country, "city": str(data.get("city") or "")[:80],
                "official_job_url": str(data.get("official_job_url") or url),
                "source_type": _source_type(url), "job_family": str(data.get("job_family") or "Other")[:60],
                "seniority": str(data.get("seniority") or "Unknown")[:40],
                "visa_sponsorship": str(data.get("visa_sponsorship") or "Unknown")[:20],
                "verification_date": now, "application_status": "Not Applied",
                "candidate_match_score": 0, "verification_notes": str(data.get("verification_notes") or "")[:300],
                "llm_model": model,
            }
            job["candidate_match_score"] = _match_score(job)
            return None if job["job_status"].lower() == "expired" else job
        except (requests.RequestException, KeyError, ValueError, TypeError) as exc:
            RUN_STATS["failed_models"].append(model)
            if model not in RUN_STATS["disabled_models"]:
                RUN_STATS["disabled_models"].append(model)
            log.warning("OpenRouter model %s failed and is disabled for this run: %s", model, exc)
    return _review_record(title, url, now, "All configured free models were unavailable, rate-limited, or returned invalid JSON in this run.")
