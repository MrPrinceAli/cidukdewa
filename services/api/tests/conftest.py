"""Test configuration. Sets isolated runtime paths before the app is imported."""
import os
import shutil
import tempfile

_TMP = tempfile.mkdtemp(prefix="cidukdewa-tests-")
os.environ["SQLITE_PATH"] = os.path.join(_TMP, "test.db")
os.environ["EVIDENCE_DIR"] = os.path.join(_TMP, "evidence")
os.environ["SESSION_SECRET"] = "test-secret-key"
os.environ["APP_ENV"] = "test"
os.environ["DEV_USER_EMAIL"] = "analyst@cidukdewa.local"
os.environ["DEV_USER_PASSWORD"] = "cidukdewa"
os.environ["DEEPSEEK_API_KEY"] = ""
os.environ["AI_API_KEY"] = ""
os.environ["AI_BASE_URL"] = ""
os.environ["AI_MODEL"] = ""
os.environ["SEARCH_API_KEY"] = ""
os.environ["TRUSTPOSITIF_ENABLED"] = "0"
os.environ["SNOWBALL_ENABLED"] = "1"
os.environ["SNOWBALL_CHAIN"] = "0"
os.environ["HUNT_NETWORK_EXTRAS"] = "0"
os.environ["HUNT_AUTO_PROBE"] = "0"
os.environ["HUNT_AUTO_ENRICH"] = "0"
os.environ["MIRROR_DOH"] = "0"
os.environ["URLSCAN_API_KEY"] = ""
os.environ["AI_AUTO_TRIAGE"] = "0"
os.environ["ENABLE_PLAYWRIGHT"] = "0"
# Neutralize the real-time contest window so scheduler tests stay deterministic
# regardless of the wall clock; tests that exercise it set the value explicitly.
os.environ["CONTEST_INTERVAL_MINUTES"] = "0"

import pytest  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import connect, init_db  # noqa: E402

_TABLES_CHILD_FIRST = [
    "assessment_requests",
    "assessment_check_runs",
    "assessment_findings",
    "assessment_scans",
    "assessment_engagements",
    "audit_events",
    "fingerprints",
    "page_facts",
    "ai_usage",
    "jobs",
    "submissions",
    "review_decisions",
    "classifications",
    "evidence",
    "observations",
    "candidate_sources",
    "candidates",
    "discovery_runs",
    "workspace_ai_settings",
    "workspace_discovery_settings",
    "workspace_attestations",
]


@pytest.fixture(autouse=True)
def reset_state():
    init_db()
    conn = connect()
    try:
        for table in _TABLES_CHILD_FIRST:
            conn.execute(f"DELETE FROM {table}")  # noqa: S608 - fixed table list
        conn.commit()
    finally:
        conn.close()
    shutil.rmtree(get_settings().evidence_dir, ignore_errors=True)
    yield
