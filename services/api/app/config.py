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
        self.dev_user_password = os.getenv("DEV_USER_PASSWORD", "cidukdewa123")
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

        # --- Automated discovery engine ---
        self.discovery_enabled = _get_bool("DISCOVERY_ENABLED", True)
        self.discovery_interval_minutes = int(os.getenv("DISCOVERY_INTERVAL_MINUTES", "0"))
        self.discovery_max_items = int(os.getenv("DISCOVERY_MAX_ITEMS", "60"))
        self.discovery_auto_inspect = _get_bool("DISCOVERY_AUTO_INSPECT", True)
        self.discovery_auto_inspect_max = int(os.getenv("DISCOVERY_AUTO_INSPECT_MAX", "12"))
        self.search_provider = os.getenv("SEARCH_PROVIDER", "serpapi")
        self.search_api_url = os.getenv("SEARCH_API_URL", "").rstrip("/")
        self.search_api_key = os.getenv("SEARCH_API_KEY", "").strip()
        self.search_engine_id = os.getenv("SEARCH_ENGINE_ID", "").strip()
        self.urlhaus_api_key = os.getenv("URLHAUS_API_KEY", "").strip()
        self.urlscan_api_key = os.getenv("URLSCAN_API_KEY", "").strip()
        self.discovery_keywords = os.getenv(
            "DISCOVERY_KEYWORDS",
            "slot, togel, judi, casino, taruhan, bandar, gacor, maxwin, deposit, "
            "bonus, rtp, poker, sbobet, toto, pinjol, phishing, investasi, "
            "scatter, mahjong, olympus, pragmatic, jackpot, parlay, sabung, hoki, rungkad, "
            "link alternatif, situs resmi",
        )
        self.discovery_tlds = os.getenv(
            "DISCOVERY_TLDS", ".id, .co.id, .my.id, .biz.id, .online, .xyz, .top, .site, .vip"
        )
        self.discovery_seed_urls = os.getenv("DISCOVERY_SEED_URLS", "")
        self.discovery_queries = os.getenv(
            "DISCOVERY_QUERIES",
            "situs slot gacor, link alternatif togel, bandar judi online, "
            "situs taruhan bola, deposit pulsa slot, maxwin slot online, "
            # compromised institutional sites injected with gambling pages
            "slot gacor site:ac.id, slot gacor site:go.id, togel site:sch.id, "
            "situs slot site:desa.id, slot gacor site:or.id, maxwin site:go.id, "
            "togel site:ac.id, slot online site:sch.id, rtp slot site:go.id, "
            "judi online site:desa.id, slot gacor site:my.id, link alternatif site:web.id, "
            # illegal lending and scams
            "pinjaman online cair tanpa jaminan, pinjol cepat cair modal ktp, "
            "pinjaman dana tunai tanpa bi checking, investasi profit harian pasti, "
            "robot trading profit per hari, klaim saldo dana kaget, "
            # fake jobs and illegal drugs
            "kerja online dibayar per tugas, like video dibayar per hari, "
            "jual cytotec asli, obat aborsi cod, jual obat penggugur kandungan",
        )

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
