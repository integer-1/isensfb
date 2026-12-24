import datetime as dt
from fractions import Fraction
from pathlib import Path

import pytest

from app.db.database import connect
from app.ingest.loader import ingest_bytes, ingest_file
from app.ingest.validator import REQUIRED_COLUMNS
from app.kpi.alerts import DEFAULT_THRESHOLDS
from app.kpi.settings import set_target, set_threshold
from app.kpi.weekly import build_week

SOURCE_CSV = Path(__file__).parents[1] / "data" / "beoltoon_daily_sales_final.csv"
MONDAY = dt.date(2027, 1, 4)


@pytest.fixture
def conn():
    connection = connect(":memory:")
    yield connection
    connection.close()


def row(day=0, store=1, area="SEOUL", **changes):
    """One day; day is counted from Monday 2027-01-04."""
    values = dict(
        date=(MONDAY + dt.timedelta(days=day)).isoformat(),
        store_id=f"BT{store:03d}", store_name=f"가상 {store}", area_id=area,
        customer_count=100, usage_sales=700000, food_sales=300000, total_sales=1000000,
        total_work_hours=20, labor_cost=240000, food_cost=105000, other_cost=300000,
        target_sales=1000000,
    )
    values.update(changes)
    return values


def load(conn, rows):
    lines = [",".join(REQUIRED_COLUMNS)]
    lines += [",".join(str(r[c]) for c in REQUIRED_COLUMNS) for r in rows]
    ingest_bytes(conn, "\n".join(lines).encode(), "test.csv", "cli")


def first_store(conn, start=MONDAY):
    return build_week(conn, start)["stores"][0]


def test_weekly_ratio_uses_sums_not_daily_average(conn):
    load(conn, [
        row(0, labor_cost=240000),
        row(1, usage_sales=2700000, total_sales=3000000),
    ])
    kpis = first_store(conn)["kpis"]
    assert kpis["labor_cost_rate"] == 12  # 480,000 / 4,000,000; daily average is 16
    assert kpis["average_ticket"] == 20000


def test_zero_customers_gives_no_ticket(conn):
    load(conn, [row(customer_count=0)])
    assert first_store(conn)["kpis"]["average_ticket"] is None


def test_missing_cost_blocks_profit_but_not_sales(conn):
    load(conn, [row(store=1, food_cost=""), row(store=2)])
    data = build_week(conn, MONDAY)
    store = data["stores"][0]
    assert store["kpis"]["total_sales"] == 1000000
    assert store["kpis"]["operating_profit"] is None
    assert store["alert"]["level"] == "normal"
    assert {"operating_margin", "food_cost_rate"} <= set(store["alert"]["unavailable"])
    assert data["overall"]["operating_profit"] is None
    reference = data["overall"]["reference_profit"]
    assert (reference["included_stores"], reference["total_stores"]) == (1, 2)
    assert reference["operating_profit"] == 355000


def test_labor_mismatch_blocks_labor_and_profit(conn):
    load(conn, [row(labor_cost=100000)])
    kpis = first_store(conn)["kpis"]
    assert kpis["labor_cost_rate"] is None and kpis["operating_profit"] is None


@pytest.mark.parametrize("metric,value,level", [
    ("target_achievement", "100", "normal"), ("target_achievement", "99.99", "warning"),
    ("target_achievement", "85", "warning"), ("target_achievement", "84.99", "critical"),
    ("sales_growth", "-5", "normal"), ("sales_growth", "-15", "warning"),
    ("sales_growth", "-15.01", "critical"),
    ("operating_margin", "20", "normal"), ("operating_margin", "10", "warning"),
    ("operating_margin", "9.99", "critical"),
    ("labor_cost_rate", "25", "normal"), ("labor_cost_rate", "35", "warning"),
    ("labor_cost_rate", "35.01", "critical"),
    ("food_cost_rate", "35", "normal"), ("food_cost_rate", "40", "warning"),
    ("food_cost_rate", "40.01", "critical"),
])
def test_threshold_boundaries(metric, value, level):
    assert DEFAULT_THRESHOLDS[metric].judge(Fraction(value)) == level


def test_highest_level_wins(conn):
    # achievement 50% is critical, labor rate 30% is warning
    load(conn, [row(target_sales=2000000, total_work_hours=25, labor_cost=300000)])
    alert = first_store(conn)["alert"]
    assert alert["level"] == "critical"
    assert {r["metric"] for r in alert["reasons"]} >= {"target_achievement", "labor_cost_rate"}


def test_threshold_and_target_changes_recalculate(conn):
    load(conn, [row()])
    assert first_store(conn)["alert"]["level"] == "normal"

    set_threshold(conn, "labor_cost_rate", 20, 30)
    assert first_store(conn)["alert"]["level"] == "warning"

    set_target(conn, "BT001", 2000000, "2027-01-01")
    assert first_store(conn)["kpis"]["target_achievement"] == 50
    assert first_store(conn)["alert"]["level"] == "critical"
    original = conn.execute("SELECT target_sales FROM daily_records").fetchone()[0]
    assert original == 1000000

    set_target(conn, "BT001", None, "2027-01-01")
    assert first_store(conn)["kpis"]["target_achievement"] == 100


def test_invalid_threshold_order_is_refused(conn):
    with pytest.raises(ValueError):
        set_threshold(conn, "labor_cost_rate", 40, 30)


def test_incomplete_week_compares_same_elapsed_days(conn):
    previous = [row(d, total_sales=1000000) for d in range(-7, 0)]
    load(conn, previous + [row(0, usage_sales=800000, total_sales=1100000)])
    data = build_week(conn, MONDAY)
    assert data["status"] == "incomplete" and data["provisional"]
    assert data["overall"]["comparable"]
    assert data["overall"]["sales_growth"] == 10  # Monday vs Monday only


def test_incomplete_week_without_matching_days_is_not_comparable(conn):
    load(conn, [row(-6), row(0)])  # previous Monday is missing
    data = build_week(conn, MONDAY)
    assert not data["overall"]["comparable"]
    assert data["overall"]["sales_growth"] is None


def test_past_week_with_missing_day_is_complete_with_gaps(conn):
    load(conn, [row(d) for d in range(7) if d != 2] + [row(7)])
    data = build_week(conn, MONDAY)
    assert data["status"] == "complete" and data["has_gaps"]
    assert data["stores"][0]["missing_days"] == 1


def test_sunday_waits_for_every_store(conn):
    load(conn, [row(d, store=1) for d in range(7)] + [row(0, store=2)])
    assert build_week(conn, MONDAY)["status"] == "incomplete"


def test_store_area_and_overall_totals_match(conn):
    ingest_file(conn, SOURCE_CSV)
    weeks = ["2026-11-23", "2026-11-30", "2026-12-07", "2026-12-14", "2026-12-21"]
    grand_total = 0
    for start in weeks:
        data = build_week(conn, start)
        overall = data["overall"]["total_sales"]
        assert sum(s["kpis"]["total_sales"] for s in data["stores"]) == overall
        assert sum(a["total_sales"] for a in data["areas"].values()) == overall
        grand_total += overall
    assert grand_total == 1254023100
    assert build_week(conn, "2026-12-14")["status"] == "complete"
    assert build_week(conn, "2026-12-21")["status"] == "incomplete"
