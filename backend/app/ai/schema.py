"""Shape of an AI analysis. Facts (observations) and guesses (hypotheses) are separate."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

# metric key -> (Korean label, unit)
METRICS = {
    "total_sales": ("총매출", "won"),
    "target_achievement": ("목표 달성률", "percent"),
    "customer_count": ("이용 고객 수", "count"),
    "average_ticket": ("객단가", "won"),
    "total_cost": ("총비용", "won"),
    "operating_profit": ("운영손익", "won"),
    "operating_margin": ("운영이익률", "percent"),
    "labor_cost": ("인건비", "won"),
    "labor_cost_rate": ("인건비율", "percent"),
    "food_cost_rate": ("식음료 원가율", "percent"),
    "other_cost_rate": ("기타 비용률", "percent"),
    "sales_per_work_hour": ("근무시간당 매출", "won"),
    "customers_per_work_hour": ("근무시간당 고객 수", "count"),
    "total_work_hours": ("총 근무시간", "count"),
    "usage_sales_share": ("이용료 매출 비중", "percent"),
    "food_sales_share": ("식음료 매출 비중", "percent"),
    "food_sales_per_customer": ("고객당 식음료 매출", "won"),
    "food_gross_margin": ("식음료 매출총이익률", "percent"),
    "sales_growth": ("전주 대비 매출 증감률", "percent"),
    "customer_growth": ("전주 대비 고객 수 증감률", "percent"),
    "labor_cost_growth": ("전주 대비 인건비 증감률", "percent"),
    "work_hours_growth": ("전주 대비 근무시간 증감률", "percent"),
}
Metric = Literal[tuple(METRICS)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Observation(Strict):
    description: str
    subject: str  # "self", an area id or an alerted store name
    metrics: list[Metric]


class Action(Strict):
    title: str
    detail: str
    priority: Literal["high", "medium", "low"]
    owner: str
    success_metric: Metric
    success_criterion: str


class Analysis(Strict):
    summary: str
    observations: list[Observation]
    week_over_week: str
    hypotheses: list[str]
    checks_needed: list[str]
    actions: list[Action]
