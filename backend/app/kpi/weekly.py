"""Weekly aggregation (Monday to Sunday) for all, per area and per store."""

import datetime as dt
import sqlite3

from app.kpi.alerts import evaluate
from app.kpi.metrics import compute_growth, compute_kpis
from app.kpi.settings import current_thresholds, load_rows

WEEK = dt.timedelta(days=7)


def week_start(date: str) -> dt.date:
    day = dt.date.fromisoformat(date)
    return day - dt.timedelta(days=day.weekday())


def week_status(conn: sqlite3.Connection, start: dt.date) -> str:
    """A week is complete once its data is final.

    That is when later data exists, or Sunday has arrived for every known store.
    """
    end = start + dt.timedelta(days=6)
    latest = conn.execute("SELECT MAX(date) FROM daily_records").fetchone()[0]
    if latest is None or latest < end.isoformat():
        return "incomplete"
    if latest > end.isoformat():
        return "complete"
    missing = conn.execute(
        "SELECT COUNT(*) FROM stores WHERE store_id NOT IN"
        " (SELECT store_id FROM daily_records WHERE date = ?)",
        (end.isoformat(),),
    ).fetchone()[0]
    return "incomplete" if missing else "complete"


def list_weeks(conn: sqlite3.Connection) -> list[dict]:
    dates = conn.execute("SELECT DISTINCT date FROM daily_records")
    starts = sorted({week_start(row["date"]) for row in dates})
    return [
        {"week_start": s.isoformat(), "status": week_status(conn, s)} for s in starts
    ]


def _summarize(current: list[dict], previous: list[dict]) -> dict:
    """KPIs for one scope, with growth only when both periods cover the same days."""
    expected = {
        (r["store_id"], (dt.date.fromisoformat(r["date"]) - WEEK).isoformat())
        for r in current
    }
    comparable = bool(current) and expected == {
        (r["store_id"], r["date"]) for r in previous
    }
    kpis = compute_kpis(current)
    kpis.update(compute_growth(kpis, compute_kpis(previous) if comparable else None))
    kpis["comparable"] = comparable
    kpis["days"] = len({r["date"] for r in current})
    return kpis


def _reference_profit(rows: list[dict]) -> dict | None:
    """Profit of only the stores with complete costs, shown when the total is N/A."""
    by_store: dict[str, list] = {}
    for row in rows:
        by_store.setdefault(row["store_id"], []).append(row)
    complete = [
        group for group in by_store.values()
        if compute_kpis(group)["operating_profit"] is not None
    ]
    if not complete:
        return None
    kpis = compute_kpis([row for group in complete for row in group])
    return {
        "operating_profit": kpis["operating_profit"],
        "operating_margin": kpis["operating_margin"],
        "included_stores": len(complete),
        "total_stores": len(by_store),
    }


def build_week(conn: sqlite3.Connection, start: str | dt.date) -> dict:
    start = week_start(str(start))
    end = start + dt.timedelta(days=6)
    status = week_status(conn, start)
    current = load_rows(conn, start.isoformat(), end.isoformat())
    previous = load_rows(conn, (start - WEEK).isoformat(), (end - WEEK).isoformat())
    if status == "incomplete" and current:
        # Compare against the same elapsed weekdays of the previous week.
        cutoff = (dt.date.fromisoformat(max(r["date"] for r in current)) - WEEK)
        previous = [r for r in previous if r["date"] <= cutoff.isoformat()]

    def scope(key: str, value: str) -> dict:
        rows = [r for r in current if r[key] == value]
        summary = _summarize(rows, [r for r in previous if r[key] == value])
        if summary["operating_profit"] is None and key == "area_id":
            summary["reference_profit"] = _reference_profit(rows)
        return summary

    overall = _summarize(current, previous)
    if overall["operating_profit"] is None:
        overall["reference_profit"] = _reference_profit(current)

    known = conn.execute(
        "SELECT store_id, store_name, area_id FROM stores s WHERE EXISTS"
        " (SELECT 1 FROM daily_records d WHERE d.store_id = s.store_id AND d.date <= ?)"
        " ORDER BY store_id",
        (end.isoformat(),),
    ).fetchall()
    areas = {a: scope("area_id", a) for a in sorted({s["area_id"] for s in known})}
    thresholds = current_thresholds(conn)

    expected_days = 7
    if status == "incomplete" and current:
        expected_days = (dt.date.fromisoformat(max(r["date"] for r in current)) - start).days + 1

    stores = []
    for store in known:
        kpis = scope("store_id", store["store_id"])
        stores.append({
            **dict(store),
            "kpis": kpis,
            "missing_days": expected_days - kpis["days"],
            "alert": evaluate(kpis, thresholds, areas[store["area_id"]]),
        })

    return {
        "week_start": start.isoformat(),
        "week_end": end.isoformat(),
        "status": status,
        "provisional": status == "incomplete",
        "has_gaps": any(s["missing_days"] for s in stores),
        "overall": overall,
        "areas": areas,
        "stores": stores,
    }
