"""Settings read from backend/.env (pydantic-settings). Never print or log the key."""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"
CACHE_DIR = DATA_DIR / "cache"
PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"
SEED_ALERTS = BACKEND_DIR / "seed" / "alerts.json"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", env_file_encoding="utf-8", extra="ignore")

    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.8-flash"
    GEMINI_FALLBACK_MODEL: str = "gemini-3.5-flash"
    GEMINI_TTS_MODEL: str = "gemini-3.8-flash-tts"
    DATABASE_URL: str = "sqlite:///./data/dawacheck.db"
    DEMO_CACHE: bool = False
    GEMINI_TIMEOUT_S: int = 25  # per call
    GEMINI_TOTAL_S: int = 90  # whole request: retries, backoff, fallback and JSON retry
    # DRAP discovery politeness ("Check DRAP now"): pause between requests, cap per run, gap between runs.
    DRAP_REQUEST_DELAY_S: float = 1.5
    DRAP_MAX_REQUESTS: int = 30
    DRAP_MIN_INTERVAL_S: int = 60


@lru_cache
def get_settings() -> Settings:
    return Settings()


def resolve_db_url(url: str) -> str:
    """Make a relative SQLite path relative to backend/, so the app runs from any folder."""
    prefix = "sqlite:///"
    if url.startswith(prefix):
        path = Path(url[len(prefix):])
        if not path.is_absolute():
            path = (BACKEND_DIR / path).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        return prefix + path.as_posix()
    return url
