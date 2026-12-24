"""Print weekly KPIs and alerts: python -m app.kpi_cli [--db PATH]"""

import argparse

from app.config import DEFAULT_DB_PATH
from app.db.database import connect
from app.kpi.weekly import build_week, list_weeks


def fmt(value, suffix="%"):
    return "N/A" if value is None else f"{float(value):,.1f}{suffix}"


def main() -> None:
    parser = argparse.ArgumentParser(description="주간 KPI 및 경고")
    parser.add_argument("--db", default=DEFAULT_DB_PATH)
    conn = connect(parser.parse_args().db)
    for week in list_weeks(conn):
        data = build_week(conn, week["week_start"])
        total = data["overall"]
        levels = [s["alert"]["level"] for s in data["stores"]]
        label = "미완료" if data["provisional"] else "완료"
        print(
            f"{data['week_start']} [{label}] 매출 {fmt(total['total_sales'], '원')}"
            f" 달성률 {fmt(total['target_achievement'])} 이익률 {fmt(total['operating_margin'])}"
            f" 전주비 {fmt(total['sales_growth'])} | 정상 {levels.count('normal')}"
            f" 주의 {levels.count('warning')} 위험 {levels.count('critical')}"
        )
    conn.close()


if __name__ == "__main__":
    main()
