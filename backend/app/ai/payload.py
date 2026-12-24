"""Build what the model receives. Only computed KPIs and alert results are sent."""

import datetime as dt
import hashlib
import json
import sqlite3

from app.ai.schema import METRICS
from app.kpi.settings import load_rows
from app.kpi.weekly import build_week

PROMPT_VERSION = 2
WEEK_SCOPE = "week"
AREA_NAMES = {
    "SEOUL": "서울", "INCHEON": "인천", "GYEONGGI": "경기",
    "CHUNGCHEONG": "충청", "JEOLLA": "전라", "GYEONGSANG": "경상",
}


def _round(value):
    return None if value is None else round(float(value), 2)


def _metrics(kpis: dict | None) -> dict | None:
    if kpis is None:
        return None
    return {key: _round(kpis.get(key)) for key in METRICS}


def _reasons(alert: dict) -> list[dict]:
    return [
        {"metric": r["metric"], "level": r["level"], "message": r["message"]}
        for r in alert["reasons"]
    ]


def _hash(data: dict) -> str:
    text = json.dumps([PROMPT_VERSION, data], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


def build_inputs(conn: sqlite3.Connection, week_start: str) -> list[dict]:
    """One input for the week summary, then one per alerted store."""
    data = build_week(conn, week_start)
    start = dt.date.fromisoformat(data["week_start"])
    previous = build_week(conn, start - dt.timedelta(days=7))
    previous_stores = {s["store_id"]: s["kpis"] for s in previous["stores"] if s["kpis"]["days"]}
    daily = load_rows(conn, data["week_start"], data["week_end"])
    alerted = [s for s in data["stores"] if s["alert"]["level"] in ("warning", "critical")]
    period = {"week_start": data["week_start"], "status": data["status"]}

    summary = {
        **period,
        "scope": "all franchise stores",
        "current_week": _metrics(data["overall"]),
        "previous_week": _metrics(previous["overall"]) if previous["overall"]["days"] else None,
        "areas": {area: _metrics(kpis) for area, kpis in data["areas"].items()},
        "previous_areas": {
            area: _metrics(kpis) for area, kpis in previous["areas"].items() if kpis["days"]
        },
        "store_count": len(data["stores"]),
        "alerted_stores": [
            {"store": s["store_name"], "area": s["area_id"], "level": s["alert"]["level"],
             "reasons": _reasons(s["alert"]),
             "current_week": _metrics(s["kpis"]),
             "previous_week": _metrics(previous_stores.get(s["store_id"]))}
            for s in alerted
        ],
    }
    inputs = [{"scope": WEEK_SCOPE, "data": summary, "hash": _hash(summary)}]

    for store in alerted:
        own = {
            **period,
            "scope": store["store_name"],
            "area": store["area_id"],
            "level": store["alert"]["level"],
            "reasons": _reasons(store["alert"]),
            "unavailable_metrics": store["alert"]["unavailable"],
            "missing_days": store["missing_days"],
            "current_week": _metrics(store["kpis"]),
            "previous_week": _metrics(previous_stores.get(store["store_id"])),
            "daily": [
                {key: row[key] for key in (
                    "date", "customer_count", "total_sales", "target_sales",
                    "total_work_hours", "labor_cost", "food_cost", "other_cost")}
                for row in daily if row["store_id"] == store["store_id"]
            ],
        }
        # The area comparison is sent but not hashed, so that a change at another
        # store does not trigger a new call for this one.
        area_before = previous["areas"].get(store["area_id"])
        comparison = {
            "area_week": _metrics(data["areas"][store["area_id"]]),
            "previous_area_week": _metrics(area_before)
            if area_before and area_before["days"] else None,
        }
        inputs.append({
            "scope": store["store_id"],
            "data": {**own, **comparison},
            "hash": _hash(own),
        })
    return inputs


def _subject(data: dict, subject: str):
    """(label, current values, previous values) of what an observation talks about."""
    is_summary = "areas" in data
    if subject == "self":
        label = "전체 가맹점" if is_summary else data["scope"]
        return label, data["current_week"], data.get("previous_week")
    if is_summary:
        if subject in data["areas"]:
            return (f"{AREA_NAMES.get(subject, subject)} 권역", data["areas"][subject],
                    data["previous_areas"].get(subject))
        for store in data["alerted_stores"]:
            if store["store"] == subject:
                return subject, store["current_week"], store["previous_week"]
    elif subject == data["area"]:
        return (f"{AREA_NAMES.get(subject, subject)} 권역", data["area_week"],
                data["previous_area_week"])
    return None


def evidence(data: dict, subject: str, metrics: list[str]) -> list[dict]:
    """Attach the computed values, so numbers shown as evidence never come from the model.

    An unknown subject gets no values rather than another subject's values.
    """
    found = _subject(data, subject)
    if found is None:
        return []
    label, current, previous = found
    return [
        {
            "metric": key,
            "subject": label,
            "label": METRICS[key][0],
            "unit": METRICS[key][1],
            "value": current[key],
            "previous": (previous or {}).get(key),
        }
        for key in dict.fromkeys(metrics)
    ]
