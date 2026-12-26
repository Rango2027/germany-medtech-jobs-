import os

def _csv(name, default):
    value = os.environ.get(name, "").strip() or default
    return [x.strip() for x in value.split(",") if x.strip()]

FIRECRAWL_API_KEY = os.environ.get("FIRECRAWL_API_KEY", "").strip()
FIRECRAWL_BASE_URL = os.environ.get("FIRECRAWL_BASE_URL", "https://api.firecrawl.dev/v2").rstrip("/")
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
OPENROUTER_BASE_URL = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
OPENROUTER_FREE_MODELS = _csv(
    "OPENROUTER_FREE_MODELS",
    "google/gemma-4-26b-a4b-it:free,nvidia/nemotron-3.5-lightning:free,openrouter/free",
)
OPENROUTER_MAX_OUTPUT_TOKENS = int(os.environ.get("OPENROUTER_MAX_OUTPUT_TOKENS", "600"))
# Leave headroom below OpenRouter free-variant daily request limits.
OPENROUTER_MAX_REQUESTS_PER_DAY = int(os.environ.get("OPENROUTER_MAX_REQUESTS_PER_DAY", "40"))
OPENROUTER_MAX_INPUT_CHARS = int(os.environ.get("OPENROUTER_MAX_INPUT_CHARS", "3600"))
GOOGLE_SHEET_ID = os.environ.get("GOOGLE_SHEET_ID", "").strip()
GOOGLE_SA_JSON = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
TELEGRAM_THREAD_ID = os.environ.get("TELEGRAM_THREAD_ID", "").strip()
INITIAL_START_DATE = "2026-11-16"
MIN_DAYS_BEFORE_EXPIRY = 3
MIN_FIXED_EXPIRY_DATE = "2027-01-01"
MAX_NEW_SCRAPES_PER_RUN = int(os.environ.get("MAX_NEW_SCRAPES_PER_RUN", "12"))
MAX_RESULTS_PER_QUERY = int(os.environ.get("MAX_RESULTS_PER_QUERY", "8"))
MAX_CANDIDATES_PER_RUN = int(os.environ.get("MAX_CANDIDATES_PER_RUN", "60"))
REQUEST_TIMEOUT = int(os.environ.get("REQUEST_TIMEOUT", "35"))
TABS = ["ALL JOBS", "MEDICAL EQUIPMENT", "DENTAL", "IMAGE PROCESSING & Computer Vision", "CARDIAC", "OPHTHALMIC"]
REVIEW_TAB = "REVIEW QUEUE"
BASE_HEADERS = ["Published Date & Time", "Job Title", "Company", "Location", "Category", "Salary", "Published Date", "Job URL", "Required Skills", "Experience", "German Level", "English Level", "Job Status", "First Seen", "Last Checked"]
ADDED_HEADERS = ["Verified Company", "Actual Country", "City", "Official Job URL", "Source Type", "Job Family", "Seniority", "Visa Sponsorship", "Verification Date", "Application Status", "Candidate Match Score", "Verification Notes", "Verification Status", "LLM Model"]
HEADERS = BASE_HEADERS + ADDED_HEADERS
REVIEW_HEADERS = HEADERS + ["Review Reason", "Review Status"]
SEARCH_QUERIES = [
    'Germany Medizintechnik medical device biomedical equipment field service engineer technician Servicetechniker repair maintenance',
    'Germany dental equipment Dentaltechnik Zahnarztpraxis CBCT panoramic intraoral X-ray service engineer technician',
    'Germany medical imaging radiology DICOM image processing computer vision MATLAB OpenCV medical engineer',
    'Germany ophthalmic ophthalmology OCT diagnostic equipment eye care device service engineer technician',
    'Germany cardiac cardiology ECG EKG electrophysiology medical device service technician engineer',
    'Germany medical device clinical application specialist technical support field service technical sales careers vacancy',
    'Germany medical technology manufacturer careers Medizintechniker Ingenieur Servicetechniker application specialist',
]
