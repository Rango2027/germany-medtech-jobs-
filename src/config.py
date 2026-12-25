import os

FIRECRAWL_API_KEY = os.environ.get("FIRECRAWL_API_KEY", "").strip()
FIRECRAWL_BASE_URL = os.environ.get("FIRECRAWL_BASE_URL", "https://api.firecrawl.dev/v1").rstrip("/")
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "").strip()

GOOGLE_SHEET_ID = os.environ.get("GOOGLE_SHEET_ID", "").strip()
GOOGLE_SA_JSON = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "").strip()

# تنظیمات ارسال فایل اکسل به تاپیک مشخص در سوپرگروه تلگرام
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
TELEGRAM_THREAD_ID = os.environ.get("TELEGRAM_THREAD_ID", "").strip()

# سومین دوشنبه ماه نوامبر 2026
INITIAL_START_DATE = "2026-11-16"

# شرط انقضا (حذف آگهی‌های منقضی قبل از ورود به شیت)
MIN_DAYS_BEFORE_EXPIRY = 3
MIN_FIXED_EXPIRY_DATE = "2027-01-01"

# سقف امن اسکرپ صفحات جدید در هر اجرا
MAX_NEW_SCRAPES_PER_RUN = 15
MAX_RESULTS_PER_QUERY = 8

# تب‌های نهایی گوگل شیت
TABS = [
    "ALL JOBS",
    "MEDICAL EQUIPMENT",
    "DENTAL",
    "IMAGE PROCESSING & Computer Vision",
    "CARDIAC",
    "OPHTHALMIC",
]

# ستون A: تاریخ و زمان انتشار (برای Sort و Filter Pop-up)
HEADERS = [
    "Published Date & Time",
    "Job Title",
    "Company",
    "Location",
    "Category",
    "Salary",
    "Published Date",
    "Job URL",
    "Required Skills",
    "Experience",
    "German Level",
    "English Level",
    "Job Status",
    "First Seen",
    "Last Checked",
]

# کوئری‌های هدفمند برای آلمان
SEARCH_QUERIES = [
    'Germany "Medizintechnik" OR "medical equipment" engineer OR technician OR field service',
    'Germany dental equipment OR "Dentaltechnik" OR "Panorex" OR "CBCT" engineer OR technician',
    'Germany "medical imaging" OR "radiology" OR "ultrasound" OR "Sonographie" hospital OR clinic',
    'Germany "image processing" OR "computer vision" OR "signal processing" medical OR hospital',
    'Germany "Kardiotechnik" OR "cardiac" medical device engineer OR application specialist',
    'Germany "ophthalmic" OR "Augenheilkunde" medical device OR optics engineer',
    'Germany "medical software" OR "healthcare app" OR "DICOM" developer hospital OR clinic',
]
