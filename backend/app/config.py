"""Fixed business assumptions and paths."""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_env(path: Path = PROJECT_ROOT / ".env") -> None:
    """Read KEY=value lines. Variables already set in the environment win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        name, separator, value = line.strip().partition("=")
        if separator and not name.startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("'\""))


DEFAULT_DB_PATH = Path(os.environ.get("FAMS_DB", PROJECT_ROOT / "var" / "app.db"))
FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
INBOX_DIR = Path(os.environ.get("FAMS_INBOX", PROJECT_ROOT / "data" / "inbox"))
MAX_UPLOAD_BYTES = 10 * 1024 * 1024

HOURLY_WAGE_KRW = 12_000
