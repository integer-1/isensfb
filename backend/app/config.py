"""Fixed business assumptions and paths."""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = Path(os.environ.get("FAMS_DB", PROJECT_ROOT / "var" / "app.db"))
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

HOURLY_WAGE_KRW = 12_000
