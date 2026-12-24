"""Check store totals and the overall total against the raw CSV, and write docs/reconciliation.md.

    python3 -m uv run python scripts/reconcile_check.py

The raw side is summed here with the csv module only, without the application's parsing code.
"""

import csv
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["ANTHROPIC_API_KEY"] = ""
sys.path.insert(0, str(ROOT / "backend"))

from app.db.database import connect
from app.ingest.loader import ingest_file

SOURCE = ROOT / "data" / "beoltoon_daily_sales_final.csv"
ERRORS = ROOT / "data" / "demo" / "4_errors_and_duplicates.csv"


def main():
    raw, days = Counter(), Counter()
    with open(SOURCE, encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            raw[row["store_id"]] += int(row["total_sales"])
            days[row["store_id"]] += 1
    with tempfile.TemporaryDirectory() as tmp:
        conn = connect(Path(tmp) / "check.db")
        ingest_file(conn, SOURCE)
        stored = dict(conn.execute("SELECT store_id, SUM(total_sales) FROM daily_records GROUP BY store_id").fetchall())
        overall = conn.execute("SELECT SUM(total_sales) FROM daily_records").fetchone()[0]
        conn.close()
        conn = connect(Path(tmp) / "errors.db")
        ingest_file(conn, ERRORS)
        batch = dict(conn.execute("SELECT * FROM ingest_batches").fetchone())
        conn.close()
    with open(ERRORS, encoding="utf-8", newline="") as file:
        error_total = sum(int(r["total_sales"]) for r in csv.DictReader(file))

    stores_ok = set(raw) == set(stored) and all(raw[s] == stored[s] for s in raw)
    total_ok = sum(raw.values()) == sum(stored.values()) == overall
    parts = [batch[k] for k in ("accepted_sales", "duplicate_sales", "conflict_sales", "rejected_sales")]
    errors_ok = error_total == sum(parts)

    lines = [
        "# 점포 합계와 전체 합계의 원본 대조", "",
        "## 방법", "",
        "1. 원본 CSV를 애플리케이션 코드를 거치지 않고 Python `csv` 모듈로 직접 읽어 점포별로 더합니다.",
        "2. 같은 파일을 시스템에 적재한 뒤 DB의 점포별 합계와 전체 합계를 구합니다.",
        "3. 점포별 원본 = DB, 그리고 원본 총합 = 점포 합계의 합 = 전체 합계를 확인합니다.",
        "4. 제외된 행이 있는 파일은 원본 = 저장 + 중복 + 충돌 + 오류 금액을 확인합니다.", "",
        "다시 실행: `python3 -m uv run python scripts/reconcile_check.py`", "",
        "## 전체 결과", "", "| 항목 | 금액(원) |", "| --- | ---: |",
        f"| 원본 CSV 총매출 | {sum(raw.values()):,} |",
        f"| DB 점포별 합계의 합 | {sum(stored.values()):,} |",
        f"| DB 전체 합계 | {overall:,} |",
        f"| 차이 | {sum(raw.values()) - overall:,} |", "",
        f"점포별 대조: {len(raw)}개 점포 {'모두 일치' if stores_ok else '**불일치 있음**'}", "",
        "## 오류·중복이 있는 파일 (data/demo/4_errors_and_duplicates.csv)", "",
        "| 원본 | 저장 | 중복 | 충돌 | 오류 |", "| ---: | ---: | ---: | ---: | ---: |",
        f"| {error_total:,} | " + " | ".join(f"{v:,}" for v in parts) + " |", "",
        f"원본 = 저장 + 중복 + 충돌 + 오류: {'일치' if errors_ok else '**불일치**'}", "",
        "## 점포별 대조", "", "| 점포 | 일수 | 원본 CSV | DB | 차이 |", "| --- | ---: | ---: | ---: | ---: |",
        *[f"| {s} | {days[s]} | {raw[s]:,} | {stored.get(s, 0):,} | {raw[s] - stored.get(s, 0):,} |" for s in sorted(raw)],
    ]
    (ROOT / "docs" / "reconciliation.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"stores match: {stores_ok}, total match: {total_ok} ({overall:,}), error file match: {errors_ok}")
    return 0 if stores_ok and total_ok and errors_ok else 1


if __name__ == "__main__":
    sys.exit(main())
