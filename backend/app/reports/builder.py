"""Collect everything a weekly report shows, and save it when something changed."""

import datetime as dt
import hashlib
import json
import sqlite3
import threading

from app.ai.service import week_analysis
from app.ingest.loader import TIMEZONE
from app.kpi.weekly import build_week, list_weeks
from app.web.queries import to_json

RANKED_STORES = 5
MAX_ISSUE_ROWS = 50
PRIORITY = {"high": 0, "medium": 1, "low": 2}
_lock = threading.Lock()  # request threads and the AI worker both generate reports


def _data_quality(conn: sqlite3.Connection, week: dict) -> dict:
    start, end = week["week_start"], week["week_end"]
    stored = conn.execute(
        "SELECT COALESCE(SUM(total_sales), 0), COUNT(*) FROM daily_records"
        " WHERE date BETWEEN ? AND ?", (start, end)
    ).fetchone()
    store_sum = sum(s["kpis"]["total_sales"] or 0 for s in week["stores"])
    area_sum = sum(a["total_sales"] or 0 for a in week["areas"].values())
    issues = [
        dict(row) for row in conn.execute(
            "SELECT b.file_name, i.line_no, i.severity, i.code, i.message, i.store_id,"
            " i.date, i.total_sales FROM ingest_issues i JOIN ingest_batches b ON b.id = i.batch_id"
            " WHERE i.date BETWEEN ? AND ? ORDER BY i.id", (start, end))
    ]
    summary = {}
    for severity in ("error", "conflict", "duplicate", "warning"):
        found = [i for i in issues if i["severity"] == severity]
        summary[severity] = {
            "count": len(found), "sales": sum(i["total_sales"] or 0 for i in found)
        }
    # Rows without a usable date cannot be assigned to a week, so they are listed for all.
    rejected_files = [
        dict(row) for row in conn.execute(
            "SELECT file_name, message, started_at FROM ingest_batches"
            " WHERE status = 'rejected' ORDER BY id")
    ]
    return {
        "stored_rows": stored[1],
        "stored_sales": stored[0],
        "store_sum_difference": stored[0] - store_sum,
        "area_sum_difference": stored[0] - area_sum,
        "issue_summary": summary,
        "issues": issues[:MAX_ISSUE_ROWS],
        "issue_total": len(issues),
        "rejected_files": rejected_files,
    }


def _actions(analysis: dict) -> list[dict]:
    """Week-level actions plus the high priority actions of critical stores."""
    actions = []
    summary = analysis["summary"]
    if summary["analysis"] and not summary["stale"]:
        actions += [{**a, "target": "전체"} for a in summary["analysis"]["actions"]]
    for store in analysis["critical_stores"]:
        item = analysis["stores"].get(store["store_id"])
        if item and item["analysis"] and not item["stale"]:
            actions += [
                {**a, "target": store["store_name"]}
                for a in item["analysis"]["actions"] if a["priority"] == "high"
            ]
    return sorted(actions, key=lambda a: PRIORITY[a["priority"]])


def build_report(conn: sqlite3.Connection, week_start: str) -> dict:
    week = to_json(build_week(conn, week_start))
    analysis = week_analysis(conn, week_start)
    ranked = sorted(
        (s for s in week["stores"] if s["kpis"]["target_achievement"] is not None),
        key=lambda s: s["kpis"]["target_achievement"], reverse=True,
    )
    alerted = [s for s in week["stores"] if s["alert"]["level"] in ("warning", "critical")]
    alerted.sort(key=lambda s: (s["alert"]["level"] != "critical", s["store_id"]))
    analysis["critical_stores"] = [s for s in alerted if s["alert"]["level"] == "critical"]

    wanted = [analysis["summary"]] + [analysis["stores"].get(s["store_id"]) for s in alerted]
    current = sum(bool(i and i["analysis"] and not i["stale"]) for i in wanted)
    return {
        "week_start": week["week_start"],
        "week_end": week["week_end"],
        "has_gaps": week["has_gaps"],
        "overall": week["overall"],
        "areas": week["areas"],
        "stores": week["stores"],
        "best_stores": ranked[:RANKED_STORES],
        "worst_stores": ranked[::-1][:RANKED_STORES],
        "alerted_stores": alerted,
        "ai": {
            "analyzed": current,
            "expected": len(wanted),
            "summary": analysis["summary"],
            "stores": {s["store_id"]: analysis["stores"].get(s["store_id"]) for s in alerted},
        },
        "actions": _actions(analysis),
        "data_quality": _data_quality(conn, week),
    }


def generate_report(conn: sqlite3.Connection, week_start: str) -> bool:
    """Save a new version unless the current one already has the same content."""
    with _lock:
        content = build_report(conn, week_start)
        text = json.dumps(content, ensure_ascii=False, sort_keys=True)
        digest = hashlib.sha256(text.encode()).hexdigest()
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            latest = conn.execute(
                "SELECT version, data_hash FROM reports WHERE week_start = ?"
                " ORDER BY version DESC LIMIT 1", (content["week_start"],)
            ).fetchone()
            if latest and latest["data_hash"] == digest:
                return False
            conn.execute(
                "INSERT INTO reports (week_start, version, data_hash, created_at, content)"
                " VALUES (?, ?, ?, ?, ?)",
                (content["week_start"], latest["version"] + 1 if latest else 1, digest,
                 dt.datetime.now(TIMEZONE).isoformat(timespec="seconds"), text),
            )
        return True


def refresh_reports(conn: sqlite3.Connection) -> int:
    """Create or update the report of every completed week."""
    return sum(
        generate_report(conn, week["week_start"])
        for week in list_weeks(conn) if week["status"] == "complete"
    )


def list_reports(conn: sqlite3.Connection) -> list[dict]:
    return [
        dict(row) for row in conn.execute(
            "SELECT id, week_start, version, created_at,"
            " json_extract(content, '$.ai.analyzed') AS ai_analyzed,"
            " json_extract(content, '$.ai.expected') AS ai_expected"
            " FROM reports ORDER BY week_start DESC, version DESC")
    ]
