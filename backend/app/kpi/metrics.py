"""KPI formulas. Pure functions over daily rows.

Ratios are computed from period sums (never from averaged daily ratios) and kept as
Fraction so that threshold boundaries are exact. None means "N/A / cannot be computed".
"""

from fractions import Fraction

SUM_FIELDS = (
    "customer_count", "usage_sales", "food_sales", "total_sales", "total_work_hours",
    "labor_cost", "food_cost", "other_cost", "target_sales",
)
GROWTH_FIELDS = {
    "sales_growth": "total_sales",
    "customer_growth": "customer_count",
    "labor_cost_growth": "labor_cost",
    "work_hours_growth": "total_work_hours",
}


def sum_rows(rows: list[dict]) -> dict:
    """Sum each field. One missing value makes that sum unavailable."""
    totals = {}
    for name in SUM_FIELDS:
        values = [row[name] for row in rows]
        if name == "labor_cost" and any(row["labor_mismatch"] for row in rows):
            totals[name] = None
        elif not values or None in values:
            totals[name] = None
        else:
            totals[name] = sum(Fraction(value) for value in values)
    return totals


def divide(numerator, denominator) -> Fraction | None:
    if numerator is None or denominator is None or denominator == 0:
        return None
    return Fraction(numerator) / Fraction(denominator)


def percent(numerator, denominator) -> Fraction | None:
    ratio = divide(numerator, denominator)
    return None if ratio is None else ratio * 100


def subtract(value, *others):
    if value is None or None in others:
        return None
    return value - sum(others)


def compute_kpis(rows: list[dict]) -> dict:
    t = sum_rows(rows)
    sales = t["total_sales"]
    costs = (t["labor_cost"], t["food_cost"], t["other_cost"])
    total_cost = None if None in costs else sum(costs)
    operating_profit = subtract(sales, total_cost)
    food_profit = subtract(t["food_sales"], t["food_cost"])
    return {
        **t,
        "target_achievement": percent(sales, t["target_sales"]),
        "average_ticket": divide(sales, t["customer_count"]),
        "total_cost": total_cost,
        "operating_profit": operating_profit,
        "operating_margin": percent(operating_profit, sales),
        "labor_cost_rate": percent(t["labor_cost"], sales),
        "food_cost_rate": percent(t["food_cost"], t["food_sales"]),
        "other_cost_rate": percent(t["other_cost"], sales),
        "sales_per_work_hour": divide(sales, t["total_work_hours"]),
        "customers_per_work_hour": divide(t["customer_count"], t["total_work_hours"]),
        "usage_sales_share": percent(t["usage_sales"], sales),
        "food_sales_share": percent(t["food_sales"], sales),
        "food_sales_per_customer": divide(t["food_sales"], t["customer_count"]),
        "food_gross_profit": food_profit,
        "food_gross_margin": percent(food_profit, t["food_sales"]),
    }


def compute_growth(current: dict, previous: dict | None) -> dict:
    """Percentage change against the previous period; None when not comparable."""
    growth = {}
    for name, field in GROWTH_FIELDS.items():
        now = current[field]
        before = None if previous is None else previous[field]
        ratio = None if now is None else divide(now, before)
        growth[name] = None if ratio is None else (ratio - 1) * 100
    return growth
