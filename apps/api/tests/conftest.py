"""Test configuration: real PostgreSQL (lingua_test) and Redis (db 15), in-memory e-mail.

Environment is prepared BEFORE the app is imported. Never uses paid AI providers."""

import os
import re
import subprocess
import sys
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]


def _load_dotenv() -> dict[str, str]:
    env_file = API_DIR / ".env"
    if not env_file.exists():
        return {}
    pairs = re.findall(r"^([A-Z0-9_]+)=(.*)$", env_file.read_text(encoding="utf-8"), re.M)
    return dict(pairs)


def _to_test_db(url: str) -> str:
    return re.sub(r"/([A-Za-z0-9_]+)$", lambda m: f"/{m.group(1).removesuffix('_test')}_test", url)


_dotenv = _load_dotenv()
for key in ("DATABASE_URL", "MIGRATION_DATABASE_URL"):
    base = os.environ.get(key) or _dotenv.get(key)
    if base:
        os.environ[key] = _to_test_db(base)
os.environ["ENVIRONMENT"] = "test"
os.environ["EMAIL_BACKEND"] = "memory"
os.environ["STORAGE_BACKEND"] = "memory"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["LLM_API_KEY"] = ""
os.environ["COOKIE_SECURE"] = "true"
redis_base = os.environ.get("REDIS_URL") or _dotenv.get("REDIS_URL", "redis://localhost:6379/0")
os.environ["REDIS_URL"] = re.sub(r"/\d+$", "/15", redis_base)

import pytest  # noqa: E402


def pytest_configure(config: pytest.Config) -> None:
    if os.environ.get("LLM_PROVIDER") != "mock":
        raise pytest.UsageError("Automated tests must never use a real AI provider")


@pytest.fixture(scope="session", autouse=True)
def _migrated_database() -> None:
    """Apply all migrations to the test database once per session (owner role)."""
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=API_DIR,
        check=True,
        env=os.environ.copy(),
        capture_output=True,
    )
