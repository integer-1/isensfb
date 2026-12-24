"""Read models for the screens. All numbers come from the stored data."""

import datetime as dt
import os
import sqlite3
from fractions import Fraction

from app.ingest.reconcile import reconcile_batch, reconcile_stores
from app.kpi.metrics import compute_kpis
from app.kpi.settings import current_thresholds, load_rows
from app.kpi.weekly import build_week, list_weeks, week_start

HISTORY_WEEKS = 12


def to_json(value):
    """Turn exact fractions into plain numbers."""
    if isinstance(value, Fraction):
        return value.numerator if value.denominator == 1 else float(value)
    if isinstance(value, dict):
        return {key: to_json(item) for key, item in value.items()}
    if isinstance(value, list):
        return [to_json(item) for item in value]
    return value


def data_range(conn: sqlite3.Connection) -> dict:
    row = conn.execute("SELECT MIN(date), MAX(date), COUNT(*) FROM daily_records").fetchone()
    return {"first_date": row[0], "last_date": row[1], "rows": row[2]}


def _group(rows: list[dict], key: str) -> dict[str, list]:
    groups: dict[str, list] = {}
    for row in rows:
        groups.setdefault(row[key], []).append(row)
    return groups


def _series(rows: list[dict], key) -> list[dict]:
    groups: dict[str, list] = {}
    for row in rows:
        groups.setdefault(key(row), []).append(row)
    return [
        {
            "label": label,
            "total_sales": sum(r["total_sales"] for r in group),
            "target_sales": None
            if any(r["target_sales"] is None for r in group)
            else sum(r["target_sales"] for r in group),
            "days": len({r["date"] for r in group}),
        }
        for label, group in sorted(groups.items())
    ]


def trend(conn: sqlite3.Connection) -> dict:
    rows = load_rows(conn, "0000-01-01", "9999-12-31")
    return {
        "daily": _series(rows, lambda r: r["date"]),
        "weekly": _series(rows, lambda r: week_start(r["date"]).isoformat()),
    }


def _stores(conn: sqlite3.Connection) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM stores ORDER BY store_id")]


def period(conn: sqlite3.Connection, start: str, end: str) -> dict:
    """KPIs for any date range. Alert levels are weekly only, so none are given here."""
    rows = load_rows(conn, start, end)
    by_store = _group(rows, "store_id")
    return {
        "start": start,
        "end": end,
        "overall": compute_kpis(rows),
        "areas": {a: compute_kpis(g) for a, g in sorted(_group(rows, "area_id").items())},
        "stores": [
            {**s, "days": len(by_store[s["store_id"]]),
             "kpis": compute_kpis(by_store[s["store_id"]])}
            for s in _stores(conn) if s["store_id"] in by_store
        ],
    }


def store_detail(conn: sqlite3.Connection, store_id: str) -> dict | None:
    store = conn.execute("SELECT * FROM stores WHERE store_id = ?", (store_id,)).fetchone()
    if store is None:
        return None
    history = []
    for week in list_weeks(conn)[-HISTORY_WEEKS:]:
        data = build_week(conn, week["week_start"])
        for item in data["stores"]:
            if item["store_id"] == store_id:
                history.append({
                    "week_start": data["week_start"],
                    "status": data["status"],
                    "kpis": item["kpis"],
                    "alert": item["alert"],
                    "missing_days": item["missing_days"],
                    "area_kpis": data["areas"][item["area_id"]],
                })
    daily = [r for r in load_rows(conn, "0000-01-01", "9999-12-31") if r["store_id"] == store_id]
    return {**dict(store), "history": history, "daily": daily}


def ai_status() -> dict:
    """AI analysis is not built yet; only report whether a key is present."""
    return {"implemented": False, "key_configured": bool(os.environ.get("ANTHROPIC_API_KEY"))}


def data_status(conn: sqlite3.Connection) -> dict:
    batches = []
    for row in conn.execute("SELECT * FROM ingest_batches ORDER BY id DESC LIMIT 100"):
        batches.append({**dict(row), "reconciliation": reconcile_batch(conn, row["id"])})
    issues = [
        dict(row) for row in conn.execute(
            "SELECT i.*, b.file_name FROM ingest_issues i"
            " JOIN ingest_batches b ON b.id = i.batch_id ORDER BY i.id DESC LIMIT 500"
        )
    ]
    counts = dict(conn.execute(
        "SELECT severity, COUNT(*) FROM ingest_issues GROUP BY severity"
    ).fetchall())
    return {
        "range": data_range(conn),
        "store_count": conn.execute("SELECT COUNT(*) FROM stores").fetchone()[0],
        "batches": batches,
        "issues": issues,
        "issue_counts": counts,
        "store_reconciliation": reconcile_stores(conn),
        "ai": ai_status(),
    }


def settings(conn: sqlite3.Connection) -> dict:
    thresholds = [
        {
            "metric": t.metric, "label": t.label, "higher_is_better": t.higher_is_better,
            "normal": t.normal, "warning": t.warning,
        }
        for t in current_thresholds(conn).values()
    ]
    changes = [
        dict(r) for r in conn.execute(
            "SELECT c.*, s.store_name FROM target_changes c JOIN stores s USING (store_id)"
            " ORDER BY c.id DESC"
        )
    ]
    return {
        "thresholds": thresholds,
        "stores": _stores(conn),
        "target_changes": changes,
        "today": dt.date.today().isoformat(),
        "ai": ai_status(),
    }
