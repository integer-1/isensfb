"""Rule-based anomaly detection. No AI involved."""

from dataclasses import dataclass
from fractions import Fraction

NORMAL, WARNING, CRITICAL, UNAVAILABLE = "normal", "warning", "critical", "unavailable"
SEVERITY = {NORMAL: 0, WARNING: 1, CRITICAL: 2}


@dataclass(frozen=True)
class Threshold:
    """Both bounds are inclusive.

    higher_is_better: normal if value >= normal, warning if value >= warning.
    otherwise:        normal if value <= normal, warning if value <= warning.
    """

    metric: str
    label: str
    higher_is_better: bool
    normal: Fraction
    warning: Fraction

    def judge(self, value: Fraction | None) -> str:
        if value is None:
            return UNAVAILABLE
        sign = 1 if self.higher_is_better else -1
        if sign * value >= sign * self.normal:
            return NORMAL
        if sign * value >= sign * self.warning:
            return WARNING
        return CRITICAL


def _threshold(metric, label, higher_is_better, normal, warning) -> Threshold:
    return Threshold(metric, label, higher_is_better, Fraction(normal), Fraction(warning))


# Fictional initial values, not real business standards.
DEFAULT_THRESHOLDS = {
    t.metric: t
    for t in (
        _threshold("target_achievement", "매출 목표 달성률", True, 100, 85),
        _threshold("sales_growth", "전주 대비 매출 증감률", True, -5, -15),
        _threshold("operating_margin", "운영이익률", True, 20, 10),
        _threshold("labor_cost_rate", "인건비율", False, 25, 35),
        _threshold("food_cost_rate", "식음료 원가율", False, 35, 40),
    )
}


def evaluate(kpis: dict, thresholds: dict, region_kpis: dict | None = None) -> dict:
    """Judge one store. The store takes the highest level among its metrics."""
    reasons, unavailable, levels = [], [], []
    by_metric = {}
    for metric, threshold in thresholds.items():
        value = kpis[metric]
        level = threshold.judge(value)
        by_metric[metric] = level
        if level == UNAVAILABLE:
            unavailable.append(metric)
            continue
        levels.append(level)
        if level == NORMAL:
            continue
        bound = threshold.normal if level == WARNING else threshold.warning
        relation = "미만" if threshold.higher_is_better else "초과"
        reasons.append({
            "metric": metric,
            "label": threshold.label,
            "level": level,
            "value": value,
            "bound": bound,
            "region_value": None if region_kpis is None else region_kpis[metric],
            "message": f"{threshold.label} {float(value):.2f}% "
                       f"(기준 {float(bound):g}% {relation})",
        })
    overall = max(levels, key=SEVERITY.__getitem__) if levels else UNAVAILABLE
    return {
        "level": overall,
        "metrics": by_metric,
        "reasons": reasons,
        "unavailable": unavailable,
    }
