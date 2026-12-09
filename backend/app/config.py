"""App settings, read from environment variables (and backend/.env if it exists)."""
import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


def _bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    database_url: str = os.getenv("DATABASE_URL") or f"sqlite:///{BACKEND_DIR / 'beav.db'}"
    dev_mode: bool = _bool("DEV_MODE", True)
    frontend_url: str = (os.getenv("FRONTEND_URL") or "http://localhost:5173").rstrip("/")
    session_days: int = int(os.getenv("SESSION_DAYS") or 7)

    telegram_bot_token: str = os.getenv("TELEGRAM_BOT_TOKEN") or ""
    telegram_bot_username: str = os.getenv("TELEGRAM_BOT_USERNAME") or "beav_volunteer_bot"
    telegram_alert_chat_id: str = os.getenv("TELEGRAM_ALERT_CHAT_ID") or ""

    ai_provider: str = (os.getenv("AI_PROVIDER") or "local").lower()
    ai_model: str = os.getenv("AI_MODEL") or "claude-opus-5-5"

    verify_code_minutes: int = 30
    invitation_days: int = 7


settings = Settings()
