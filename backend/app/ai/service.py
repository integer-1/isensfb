"""Run analyses in the background, store them and read them back."""

import datetime as dt
import json
import logging
import os
import queue
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from app.ai.client import MODEL, analyze, default_client
from app.ai.payload import WEEK_SCOPE, build_inputs, evidence
from app.db.database import connect
from app.ingest.loader import TIMEZONE
from app.kpi.weekly import list_weeks

PARALLEL_CALLS = 4
log = logging.getLogger(__name__)


def api_key() -> str:
    return os.environ.get("ANTHROPIC_API_KEY", "").strip()


def latest_complete_week(conn: sqlite3.Connection) -> str | None:
    complete = [w["week_start"] for w in list_weeks(conn) if w["status"] == "complete"]
    return complete[-1] if complete else None


def _latest_run(conn, week_start: str, scope: str, status: str | None = None):
    query = "SELECT * FROM ai_runs WHERE week_start = ? AND scope = ?"
    params = [week_start, scope]
    if status:
        query += " AND status = ?"
        params.append(status)
    return conn.execute(query + " ORDER BY id DESC LIMIT 1", params).fetchone()


def _save(conn, week_start: str, item: dict, started: str, duration: int, result) -> None:
    content = None
    if result.analysis is not None:
        analysis = result.analysis.model_dump()
        for observation in analysis["observations"]:
            observation["evidence"] = evidence(
                item["data"], observation.pop("subject"), observation.pop("metrics")
            )
        content = json.dumps(analysis, ensure_ascii=False)
    with conn:
        run_id = conn.execute(
            "INSERT INTO ai_runs (week_start, scope, status, error, model, input_hash,"
            " input_tokens, output_tokens, started_at, duration_ms, content)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (week_start, item["scope"], "success" if content else "failed", result.error,
             result.model, item["hash"], result.input_tokens, result.output_tokens,
             started, duration, content),
        ).lastrowid
        conn.executemany(
            "INSERT INTO ai_attempts (run_id, attempt_no, error, duration_ms) VALUES (?, ?, ?, ?)",
            [(run_id, n, a["error"], a["duration_ms"]) for n, a in enumerate(result.attempts, 1)],
        )


def run_week(conn, week_start: str, client, sleep=time.sleep) -> int:
    """Analyze what has no successful result for the current input. Returns calls made."""
    todo = []
    for item in build_inputs(conn, week_start):
        done = _latest_run(conn, week_start, item["scope"], "success")
        if not done or done["input_hash"] != item["hash"]:
            todo.append(item)
    if not todo:
        return 0

    def call(item):
        started = dt.datetime.now(TIMEZONE).isoformat(timespec="seconds")
        begin = time.perf_counter()
        result = analyze(client, item["data"], sleep)
        return item, started, round((time.perf_counter() - begin) * 1000), result

    # The first call goes alone: a bad key or request would fail all the others too.
    first = call(todo[0])
    _save(conn, week_start, *first)
    if first[3].fatal:
        return 1
    with ThreadPoolExecutor(PARALLEL_CALLS) as pool:
        for outcome in pool.map(call, todo[1:]):
            _save(conn, week_start, *outcome)
    return len(todo)


class Analyzer:
    """A single background worker. Without an API key nothing is called or recorded."""

    def __init__(self, db_path, client_factory=default_client, on_analyzed=None):
        self.db_path = db_path
        self.on_analyzed = on_analyzed  # called with (conn) after new results
        self.client_factory = client_factory
        self._queue: queue.Queue = queue.Queue()
        self._pending: set = set()
        self._lock = threading.Lock()
        self._thread = None

    def request(self, week_start: str | None = None) -> bool:
        """Queue a week; None means the latest complete week at run time."""
        if not api_key():
            return False
        with self._lock:
            if week_start not in self._pending:
                self._pending.add(week_start)
                self._queue.put(week_start)
            if self._thread is None:
                self._thread = threading.Thread(target=self._work, daemon=True)
                self._thread.start()
        return True

    @property
    def running(self) -> bool:
        return self._queue.unfinished_tasks > 0

    def wait(self) -> None:
        self._queue.join()

    def _work(self) -> None:
        while True:
            week_start = self._queue.get()
            with self._lock:
                self._pending.discard(week_start)
            try:
                conn = connect(self.db_path)
                try:
                    week = week_start or latest_complete_week(conn)
                    if week and run_week(conn, week, self.client_factory(api_key())):
                        if self.on_analyzed:
                            self.on_analyzed(conn)
                finally:
                    conn.close()
            except Exception:
                log.exception("AI analysis failed")
            finally:
                self._queue.task_done()


def week_analysis(conn, week_start: str) -> dict:
    """Stored results for the week summary and for each currently alerted store."""
    inputs = build_inputs(conn, week_start)
    week_start = inputs[0]["data"]["week_start"]
    items = {}
    for item in inputs:
        success = _latest_run(conn, week_start, item["scope"], "success")
        latest = _latest_run(conn, week_start, item["scope"])
        items[item["scope"]] = {
            "analysis": json.loads(success["content"]) if success else None,
            "created_at": success["started_at"] if success else None,
            "model": success["model"] if success else None,
            "stale": bool(success) and success["input_hash"] != item["hash"],
            "error": latest["error"] if latest and latest["status"] == "failed" else None,
        }
    summary = items.pop(WEEK_SCOPE)
    return {"week_start": week_start, "summary": summary, "stores": items}


def run_history(conn, limit: int = 100) -> list[dict]:
    runs = []
    for row in conn.execute(
        "SELECT r.*, s.store_name FROM ai_runs r LEFT JOIN stores s ON s.store_id = r.scope"
        " ORDER BY r.id DESC LIMIT ?", (limit,)
    ):
        run = dict(row)
        run.pop("content")
        run["attempts"] = [
            dict(a) for a in conn.execute(
                "SELECT attempt_no, error, duration_ms FROM ai_attempts"
                " WHERE run_id = ? ORDER BY attempt_no", (run["id"],))
        ]
        runs.append(run)
    return runs


def status(running: bool = False) -> dict:
    return {"key_configured": bool(api_key()), "model": MODEL, "running": running}
