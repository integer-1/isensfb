"""Create the demonstration CSV files in data/demo/ from the fictional source data.

    python3 -m uv run python scripts/make_demo_data.py

Each normal file holds one full week. Periods and store sets differ between files, and each
later file includes the earlier stores: a week is final only when every registered store
has reported its Sunday.
"""

import csv
import datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "data" / "demo"
# file name, source week (Monday), new week (Monday), number of stores
NORMAL = [
    ("1_normal_week_5stores.csv", "2026-11-23", "2027-01-04", 5),
    ("2_normal_week_10stores.csv", "2026-11-30", "2027-01-11", 10),
    ("3_normal_week_15stores.csv", "2026-12-14", "2027-01-18", 15),
]


def main():
    with open(ROOT / "data" / "beoltoon_daily_sales_final.csv", encoding="utf-8-sig", newline="") as file:
        rows = list(csv.DictReader(file))
    columns = list(rows[0])
    FOLDER.mkdir(exist_ok=True)

    def write(name, items):
        with open(FOLDER / name, "w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, columns, lineterminator="\n")
            writer.writeheader()
            writer.writerows(items)

    for name, source, target, stores in NORMAL:
        start = dt.date.fromisoformat(source)
        shift = dt.date.fromisoformat(target) - start
        week = {(start + dt.timedelta(days=i)).isoformat() for i in range(7)}
        write(name, [
            {**r, "date": (dt.date.fromisoformat(r["date"]) + shift).isoformat()}
            for r in rows if r["date"] in week and int(r["store_id"][2:]) <= stores
        ])

    # One day with one example of each problem.
    day = {r["store_id"]: {**r, "date": "2027-01-25"} for r in rows if r["date"] == "2026-12-14"}
    duplicate = day["BT001"]
    zero = {**day["BT002"], "customer_count": "0"}
    missing = {**day["BT003"], "food_cost": ""}
    mismatch = {**day["BT004"], "total_sales": str(int(day["BT004"]["total_sales"]) + 1000)}
    conflict = {**day["BT001"], "other_cost": str(int(day["BT001"]["other_cost"]) + 5000)}
    write("4_errors_and_duplicates.csv", [duplicate, duplicate, zero, missing, mismatch, conflict])


if __name__ == "__main__":
    main()
