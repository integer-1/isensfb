"""Administrator settings. Changes are appended, so the history is kept.

KPIs and alerts are computed on read, so a change applies to the next query.
"""

import dataclasses
import datetime as dt
import sqlite3
from fractions import Fraction

from app.ingest.loader import TIMEZONE
from app.kpi.alerts import DEFAULT_THRESHOLDS


def _now() -> str:
    return dt.datetime.now(TIMEZONE).isoformat(timespec="seconds")


def current_thresholds(conn: sqlite3.Connection) -> dict:
    result = dict(DEFAULT_THRESHOLDS)
    for row in conn.execute("SELECT * FROM threshold_changes ORDER BY id"):
        result[row["metric"]] = dataclasses.replace(
            result[row["metric"]],
            normal=Fraction(row["normal_bound"]),
            warning=Fraction(row["warning_bound"]),
        )
    return result


def set_threshold(conn: sqlite3.Connection, metric: str, normal, warning) -> None:
    if metric not in DEFAULT_THRESHOLDS:
        raise ValueError(f"알 수 없는 지표: {metric}")
    normal, warning = Fraction(str(normal)), Fraction(str(warning))
    higher = DEFAULT_THRESHOLDS[metric].higher_is_better
    if (normal < warning) if higher else (normal > warning):
        raise ValueError("정상 기준과 주의 기준의 순서가 잘못됨")
    with conn:
        conn.execute(
            "INSERT INTO threshold_changes (metric, normal_bound, warning_bound, changed_at)"
            " VALUES (?, ?, ?, ?)",
            (metric, str(normal), str(warning), _now()),
        )


def set_target(
    conn: sqlite3.Connection, store_id: str, daily_target: int | None, effective_from: str
) -> None:
    """Override a store's daily target from a date on. None restores the CSV value."""
    if daily_target is not None and daily_target < 0:
        raise ValueError("목표 매출은 0 이상이어야 함")
    effective_from = dt.date.fromisoformat(effective_from).isoformat()
    with conn:
        conn.execute(
            "INSERT INTO target_changes (store_id, daily_target, effective_from, changed_at)"
            " VALUES (?, ?, ?, ?)",
            (store_id, daily_target, effective_from, _now()),
        )


def load_rows(conn: sqlite3.Connection, start: str, end: str) -> list[dict]:
    """Daily rows of a period with target overrides applied (originals untouched).

    For each row the most recently saved change that already applies on that date wins.
    """
    rows = [
        dict(row) for row in conn.execute(
            "SELECT d.*, s.area_id FROM daily_records d JOIN stores s USING (store_id)"
            " WHERE d.date BETWEEN ? AND ? ORDER BY d.date, d.store_id",
            (start, end),
        )
    ]
    changes = conn.execute("SELECT * FROM target_changes ORDER BY id").fetchall()
    for row in rows:
        original = row["target_sales"]
        for change in changes:
            if change["store_id"] == row["store_id"] and change["effective_from"] <= row["date"]:
                target = change["daily_target"]
                row["target_sales"] = original if target is None else target
    return rows
