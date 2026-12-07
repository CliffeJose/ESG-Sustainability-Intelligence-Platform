import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
if os.getenv("ESG_SKIP_DOTENV") != "1":
    load_dotenv(BASE_DIR / ".env", override=True)


def _f(name, default):
    try:
        return float(os.getenv(name, default))
    except ValueError:
        return float(default)


def _i(name, default):
    try:
        return int(os.getenv(name, default))
    except ValueError:
        return int(default)


_storage = Path(os.getenv("STORAGE_DIR", "storage"))
STORAGE_DIR = _storage if _storage.is_absolute() else BASE_DIR / _storage
DATA_DIR = BASE_DIR / "data"

GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
LLM_MODEL = os.getenv("LLM_MODEL", "openai/gpt-oss-120b")
LLM_PRICE_IN = _f("LLM_PRICE_INPUT_PER_1M", 0.15)
LLM_PRICE_OUT = _f("LLM_PRICE_OUTPUT_PER_1M", 0.60)

EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "all-MiniLM-L6-v2")
ENABLE_SEMANTIC = os.getenv("ENABLE_SEMANTIC", "true").lower() == "true"
TOP_K = _i("RAG_TOP_K", 5)

TAVILY_API_KEY = os.getenv("TAVILY_API_KEY", "").strip()
SCRAPE_USER_AGENT = os.getenv("SCRAPE_USER_AGENT", "ESGIntelligenceBot/1.0")
SCRAPE_DELAY = _f("SCRAPE_DELAY_SECONDS", 1.5)
SCRAPE_MAX_PAGES = _i("SCRAPE_MAX_PAGES", 3)

MAX_RETRIES = _i("AGENT_MAX_RETRIES", 2)
MAPPING_WORKERS = _i("MAPPING_WORKERS", 4)

for _d in ("uploads", "cache", "runs", "reports", "questionnaires"):
    (STORAGE_DIR / _d).mkdir(parents=True, exist_ok=True)
