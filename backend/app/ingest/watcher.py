"""Process CSV files dropped into the input folder.

A file is read once its size and time stay the same between two scans, then moved to
processed/ or rejected/.
"""

import datetime as dt
import logging
import shutil
import threading
from pathlib import Path

from app.db.database import connect
from app.ingest.loader import TIMEZONE, ingest_bytes

SCAN_SECONDS = 3
log = logging.getLogger(__name__)


class FolderWatcher:
    def __init__(self, db_path, inbox: Path, max_bytes: int, on_ingested):
        self.db_path = db_path
        self.inbox = Path(inbox)
        self.max_bytes = max_bytes
        self.on_ingested = on_ingested  # called with (conn, new row count) after each file
        self._seen: dict[Path, tuple] = {}
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._work, daemon=True)

    def start(self) -> None:
        self.inbox.mkdir(parents=True, exist_ok=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=10)

    def _work(self) -> None:
        while not self._stop.wait(SCAN_SECONDS):
            try:
                self.scan()
            except Exception:
                log.exception("input folder scan failed")

    def scan(self) -> int:
        """Process the files that have stopped changing. Returns how many."""
        processed, seen = 0, {}
        for path in sorted(self.inbox.iterdir()):
            if path.name.startswith(".") or path.suffix.lower() != ".csv":
                continue
            if path.is_symlink() or not path.is_file():
                continue
            stat = path.stat()
            state = (stat.st_size, stat.st_mtime_ns)
            if self._seen.get(path) != state:
                seen[path] = state
                continue
            self._process(path, stat.st_size)
            processed += 1
        self._seen = seen
        return processed

    def _process(self, path: Path, size: int) -> None:
        conn = connect(self.db_path)
        try:
            if size > self.max_bytes:
                self._move(path, "rejected")
                log.warning("%s is larger than the upload limit", path.name)
                return
            batch_id = ingest_bytes(conn, path.read_bytes(), path.name, "folder")
            batch = conn.execute(
                "SELECT status, accepted_rows FROM ingest_batches WHERE id = ?", (batch_id,)
            ).fetchone()
            self._move(path, batch["status"])
            self.on_ingested(conn, batch["accepted_rows"])
        finally:
            conn.close()

    def _move(self, path: Path, folder: str) -> None:
        target = self.inbox / folder
        target.mkdir(exist_ok=True)
        stamp = dt.datetime.now(TIMEZONE).strftime("%Y%m%d-%H%M%S-%f")
        shutil.move(path, target / f"{stamp}_{path.name}")
