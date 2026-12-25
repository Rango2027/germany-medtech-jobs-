import json
import os
import re
from datetime import datetime, timezone
from typing import Dict, List, Optional
import requests
from src.config import OPENROUTER_API_KEY

VALID_CATEGORIES = [
    "MEDICAL EQUIPMENT",
    "DENTAL",
    "IMAGE PROCESSING & Computer Vision",
    "CARDIAC",
    "OPHTHALMIC",
]


def _get_openrouter_models() -> List[str]:
    env_models = os.environ.get("OPENROUTER_FREE_MODELS", "").strip()
    if env_models:
        models = [m.strip() for m in env_models.split(",") if m.strip()]
        if models:
            return models
    return [
        "openrouter/free",
    ]


def _clean_text_for_llm(text: str, max_chars: int = 2000) -> str:
    lines = [line.strip() for line in (text or "").splitlines() if len(line.strip()) > 3]
    return "\n".join(lines)[:max_chars]


def _keyword_fallback(title: str, url: str, content: str, now_iso: str) -> Dict:
    text = f"{title} {content}".lower()
    if any(k in text for k in ["dental", "panorex", "cbct", "zahn", "dentaltechnik"]):
        cat = "DENTAL"
    elif any(k in text for k in ["cardiac", "kardio", "ecg", "ekg", "pacemaker"]):
        cat = "CARDIAC"
    elif any(k in text for k in ["ophthalmic", "augen", "retina", "oct", "optometry"]):
        cat = "OPHTHALMIC"
    elif any(
        k in text
        for k in [
            "image processing",
            "computer vision",
            "signal processing",
            "dicom",
            "radiology",
            "mri",
            "ct ",
            "ultrasound",
            "sonographie",
        ]
    ):
        cat = "IMAGE PROCESSING & Computer Vision"
    else:
        cat = "MEDICAL EQUIPMENT"

    return {
        "published_datetime": now_iso,
        "job_title": title[:150] or "Unknown Title",
        "company": "Check URL",
        "location": "Germany",
        "category": cat,
        "salary": "Not specified",
        "published_date": now_iso[:10],
        "expiration_date": "unknown",
        "job_url": url,
        "required_skills": "",
        "experience": "Not specified",
        "german_level": "Not specified",
        "english_level": "Not specified",
        "job_status": "Active",
    }


def extract_job_data(title: str, url: str, markdown_content: str) -> Optional[Dict]:
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
    snippet = _clean_text_for_llm(markdown_content)

    if not OPENROUTER_API_KEY:
        return _keyword_fallback(title, url, snippet, now_iso)

    prompt = (
        "Extract job info for Germany ONLY. If irrelevant or expired/closed, return {\"relevant\": false}.\n"
        f"Title: {title}\nURL: {url}\nText:\n{snippet}\n\n"
        "Strict JSON ONLY with keys:\n"
        "relevant (bool), job_title, company, location (City, State), "
        "category (MEDICAL EQUIPMENT | DENTAL | IMAGE PROCESSING & Computer Vision | CARDIAC | OPHTHALMIC), "
        "salary, published_date (YYYY-MM-DD or unknown), published_time (HH:MM or 00:00), "
        "expiration_date (YYYY-MM-DD or unknown), required_skills, experience, "
        "german_level, english_level, job_status (Active | Expired | Unknown)."
    )

    for model in _get_openrouter_models():
        try:
            resp = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {OPENROUTER_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.0,
                    "max_tokens": 280,
                },
                timeout=30,
            )
            if resp.status_code in (400, 404, 429, 502, 503):
                print(f"[WARN] Model {model} unavailable ({resp.status_code}), switching next...")
                continue
            resp.raise_for_status()
            raw = resp.json()["choices"][0]["message"]["content"].strip()
            match = re.search(r"\{.*\}", raw, re.DOTALL)
            if not match:
                continue

            data = json.loads(match.group(0))
            if data.get("relevant") is False:
                return None

            status = str(data.get("job_status", "Active")).strip()
            if status.lower() == "expired":
                return None

            pub_date = str(data.get("published_date", ""))
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", pub_date):
                pub_date = now_iso[:10]
            pub_time = str(data.get("published_time", "00:00"))
            if not re.match(r"^\d{2}:\d{2}", pub_time):
                pub_time = "00:00"

            cat = data.get("category", "MEDICAL EQUIPMENT")
            if cat not in VALID_CATEGORIES:
                cat = "MEDICAL EQUIPMENT"

            return {
                "published_datetime": f"{pub_date} {pub_time[:5]}:00",
                "job_title": str(data.get("job_title", title))[:150],
                "company": str(data.get("company", "Not specified"))[:100],
                "location": str(data.get("location", "Germany"))[:100],
                "category": cat,
                "salary": str(data.get("salary", "Not specified"))[:80],
                "published_date": pub_date,
                "expiration_date": str(data.get("expiration_date", "unknown")),
                "job_url": url,
                "required_skills": str(data.get("required_skills", ""))[:200],
                "experience": str(data.get("experience", "Not specified"))[:80],
                "german_level": str(data.get("german_level", "Not specified"))[:50],
                "english_level": str(data.get("english_level", "Not specified"))[:50],
                "job_status": status or "Active",
            }
        except Exception as e:
            print(f"[WARN] Model {model} failed: {e}. Switching next...")
            continue

    return _keyword_fallback(title, url, snippet, now_iso)
