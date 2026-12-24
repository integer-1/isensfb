"""Row-level validation and cleaning. Pure functions, no database access."""

import datetime as dt
import re
from dataclasses import dataclass, field
from decimal import Decimal

from app.config import HOURLY_WAGE_KRW

REQUIRED_COLUMNS = (
    "date", "store_id", "store_name", "area_id", "customer_count",
    "usage_sales", "food_sales", "total_sales", "total_work_hours",
    "labor_cost", "food_cost", "other_cost", "target_sales",
)
TEXT_COLUMNS = ("store_id", "store_name", "area_id")
SALES_COLUMNS = ("usage_sales", "food_sales", "total_sales")
OPTIONAL_INTEGER_COLUMNS = (
    "customer_count", "labor_cost", "food_cost", "other_cost", "target_sales",
)
COST_COLUMNS = ("labor_cost", "food_cost", "other_cost")
MAX_VALUE = 10**12

_INTEGER = re.compile(r"[0-9]+")
_DECIMAL = re.compile(r"[0-9]+(\.[0-9]+)?")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


@dataclass(frozen=True)
class Issue:
    severity: str  # "error" excludes the row, "warning" keeps it
    code: str
    message: str


@dataclass
class RowResult:
    record: dict | None
    issues: list[Issue] = field(default_factory=list)
    total_sales: int | None = None  # kept even for rejected rows, for reconciliation


def parse_date(text: str) -> str | None:
    if not _DATE.fullmatch(text):
        return None
    try:
        return dt.date.fromisoformat(text).isoformat()
    except ValueError:
        return None


def parse_integer(text: str) -> int | None:
    if not _INTEGER.fullmatch(text):
        return None
    value = int(text)
    return value if value <= MAX_VALUE else None


def parse_decimal(text: str) -> Decimal | None:
    if not _DECIMAL.fullmatch(text):
        return None
    value = Decimal(text)
    return value if value <= MAX_VALUE else None


def validate_row(raw: dict[str, str]) -> RowResult:
    values = {name: (raw.get(name) or "").strip() for name in REQUIRED_COLUMNS}
    issues: list[Issue] = []
    record: dict = {}

    def error(code: str, message: str) -> None:
        issues.append(Issue("error", code, message))

    def warn(code: str, message: str) -> None:
        issues.append(Issue("warning", code, message))

    record["date"] = parse_date(values["date"])
    if record["date"] is None:
        error("invalid_date", f"날짜 형식 오류: '{values['date']}' (YYYY-MM-DD)")

    for name in TEXT_COLUMNS:
        record[name] = values[name]
        if not values[name]:
            error("missing_value", f"필수 값 누락: {name}")

    for name in SALES_COLUMNS:
        record[name] = parse_integer(values[name])
        if record[name] is None:
            error("invalid_sales", f"매출 값 오류: {name}='{values[name]}'")

    # Optional values: a bad or blank value becomes NULL and the sales stay usable.
    for name in OPTIONAL_INTEGER_COLUMNS:
        record[name] = parse_integer(values[name])
        if record[name] is None:
            kind = "비용" if name in COST_COLUMNS else "값"
            if values[name]:
                warn("invalid_value", f"{kind} 형식 오류: {name}='{values[name]}', 산출 불가 처리")
            else:
                warn("missing_value", f"{kind} 누락: {name}, 관련 지표 산출 불가")

    hours = parse_decimal(values["total_work_hours"])
    record["total_work_hours"] = None if hours is None else float(hours)
    if hours is None:
        warn("missing_value", "총 근무시간 누락 또는 형식 오류, 인건비 검증 불가")

    sales = [record[name] for name in SALES_COLUMNS]
    if None not in sales:
        usage, food, total = sales
        if usage + food != total:
            error(
                "sales_total_mismatch",
                f"매출 합계 불일치: {usage} + {food} = {usage + food}, 입력값 {total}",
            )

    record["labor_mismatch"] = 0
    if hours is not None and record["labor_cost"] is not None:
        expected = hours * HOURLY_WAGE_KRW
        if expected != record["labor_cost"]:
            record["labor_mismatch"] = 1
            warn(
                "labor_cost_mismatch",
                f"인건비 불일치: {hours}시간 × {HOURLY_WAGE_KRW} = {expected:f}, "
                f"입력값 {record['labor_cost']}, 손익 지표 산출 불가",
            )

    if record["customer_count"] == 0:
        if record["total_sales"]:
            warn("sales_without_customers", "고객 수 0인데 매출이 있음 (데이터 이상)")
        else:
            warn("zero_customers", "고객 수 0, 객단가 N/A")
    if record["target_sales"] == 0:
        warn("zero_target", "목표 매출 0, 달성률 N/A")
    if hours == 0:
        warn("zero_work_hours", "총 근무시간 0, 시간당 지표 N/A")

    rejected = any(issue.severity == "error" for issue in issues)
    return RowResult(
        record=None if rejected else record,
        issues=issues,
        total_sales=record["total_sales"],
    )
