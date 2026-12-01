"""Application configuration loaded from environment variables.

Secrets are read from the environment only and never written to source or the DB.
"""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent


def _get_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


class Settings:
    """Runtime settings. Instantiated once via get_settings()."""

    def __init__(self) -> None:
        self.app_name = os.getenv("APP_NAME", "CidukDewa")
        self.app_env = os.getenv("APP_ENV", "local")
        self.app_url = os.getenv("NEXT_PUBLIC_APP_URL", "http://localhost:8000")

        self.sqlite_path = Path(os.getenv("SQLITE_PATH", str(BASE_DIR / "data" / "cidukdewa.db")))
        self.database_url = os.getenv("DATABASE_URL", "").strip()

        self.dev_user_email = os.getenv("DEV_USER_EMAIL", "analyst@cidukdewa.local")
        self.dev_user_password = os.getenv("DEV_USER_PASSWORD", "cidukdewa")
        self.session_secret = os.getenv("SESSION_SECRET", "dev-insecure-secret-change-me")

        # Generic OpenAI-compatible provider. Users supply base URL + token.
        # DEEPSEEK_* kept as backwards-compatible fallbacks.
        self.ai_api_key = (
            os.getenv("AI_API_KEY", "").strip() or os.getenv("DEEPSEEK_API_KEY", "").strip()
        )
        self.ai_base_url = (
            os.getenv("AI_BASE_URL", "").strip() or os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
        ).rstrip("/")
        self.ai_model = os.getenv("AI_MODEL", "").strip() or os.getenv("DEEPSEEK_MODEL", "deepseek-chat")
        self.ai_provider = os.getenv("AI_PROVIDER", "openai-compatible")
        # Dedicated key for encrypting per-workspace provider settings at rest.
        self.ai_config_key = os.getenv("AI_CONFIG_KEY", "").strip() or self.session_secret
        self.llm_provider = self.ai_provider

        # Frontend origin allowed to call the JSON API with cookies.
        self.web_origin = os.getenv("WEB_ORIGIN", "http://localhost:3000").rstrip("/")
        self.crawler_url = os.getenv("CRAWLER_URL", "").rstrip("/")

        self.inspection_timeout = float(os.getenv("INSPECTION_TIMEOUT_SECONDS", "25"))
        self.max_redirects = int(os.getenv("MAX_REDIRECTS", "3"))
        self.max_html_bytes = int(os.getenv("MAX_HTML_BYTES", str(5 * 1024 * 1024)))
        self.max_screenshot_bytes = int(os.getenv("MAX_SCREENSHOT_BYTES", str(5 * 1024 * 1024)))
        self.max_total_nav_seconds = float(os.getenv("MAX_TOTAL_NAV_SECONDS", "35"))
        self.per_domain_rate_limit = float(os.getenv("PER_DOMAIN_RATE_LIMIT_SECONDS", "2"))

        self.worker_shared_secret = os.getenv("WORKER_SHARED_SECRET", "").strip()

        self.enable_playwright = _get_bool("ENABLE_PLAYWRIGHT", False)

        # Evidence is stored privately on disk for the MVP (mirrors Supabase Storage).
        self.evidence_dir = Path(os.getenv("EVIDENCE_DIR", str(BASE_DIR / "data" / "evidence")))

    @property
    def ai_enabled(self) -> bool:
        return bool(self.ai_api_key)

    # Backwards-compatible aliases.
    @property
    def deepseek_api_key(self) -> str:
        return self.ai_api_key

    @property
    def deepseek_base_url(self) -> str:
        return self.ai_base_url

    @property
    def deepseek_model(self) -> str:
        return self.ai_model

    @property
    def using_postgres(self) -> bool:
        return self.database_url.startswith(("postgres://", "postgresql://"))


@lru_cache
def get_settings() -> Settings:
    return Settings()
