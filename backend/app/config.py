"""Fixed business assumptions and paths."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "var" / "app.db"

HOURLY_WAGE_KRW = 12_000
