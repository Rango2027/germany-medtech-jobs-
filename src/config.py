import os

def _csv(name, default):
    return [x.strip() for x in os.environ.get(name, default).split(",") if x.strip()]

FIRECRAWL_API_KEY = os.environ.get("FIRECRAWL_API_KEY", "").strip()
FIRECRAWL_BASE_URL = os.environ.get("FIRECRAWL_BASE_URL", "https://api.firecrawl.dev/v1").rstrip("/")
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()
OPENROUTER_BASE_URL = os.environ.get("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
OPENROUTER_FREE_MODELS = _csv("OPENROUTER_FREE_MODELS", "openrouter/free")
OPENROUTER_MAX_OUTPUT_TOKENS = int(os.environ.get("OPENROUTER_MAX_OUTPUT_TOKENS", "420"))
OPENROUTER_MAX_INPUT_CHARS = int(os.environ.get("OPENROUTER_MAX_INPUT_CHARS", "2600"))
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
ADDED_HEADERS = ["Verified Company", "Actual Country", "City", "Official Job URL", "Source Type", "Job Family", "Seniority", "Visa Sponsorship", "Verification Date", "Application Status", "Candidate Match Score", "Verification Notes"]
HEADERS = BASE_HEADERS + ADDED_HEADERS
REVIEW_HEADERS = HEADERS + ["Review Reason", "Review Status"]
SEARCH_QUERIES = [
    'Germany Medizintechnik OR medical device field service engineer technician repair maintenance',
    'Germany dental equipment Dentaltechnik service technician field service engineer',
    'Germany Zahnarztpraxis dental imaging CBCT panoramic X-ray service engineer',
    'Germany medical imaging DICOM image processing computer vision engineer medical',
    'Germany ophthalmic equipment ophthalmology OCT diagnostic devices service engineer',
    'Germany cardiac medical devices ECG EKG electrophysiology service engineer technician',
    'Germany biomedical equipment technician hospital clinical engineering maintenance',
    'Germany medical device application specialist clinical specialist technical support',
    'Germany Hersteller Medizintechnik Karriere Servicetechniker Medizintechniker',
    'Germany MATLAB Python OpenCV medical image processing engineer healthcare',
    'Germany dental field service engineer medical equipment technical sales specialist',
]
