"""Export the AI call log and the processing history of the local database to docs/logs/.

    python3 -m uv run python scripts/export_logs.py

Analysis text and raw input rows are not exported.
"""

import csv
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUERIES = {
    "ai_runs": "SELECT id, week_start, scope, status, error, model, input_tokens, output_tokens,"
               " started_at, duration_ms FROM ai_runs ORDER BY id",
    "ai_attempts": "SELECT run_id, attempt_no, error, duration_ms FROM ai_attempts ORDER BY run_id, attempt_no",
    "processing_history": "SELECT * FROM ingest_batches ORDER BY id",
    "processing_issues": "SELECT id, batch_id, line_no, severity, code, message, store_id, date"
                         " FROM ingest_issues ORDER BY id",
    "reports": "SELECT id, week_start, version, created_at FROM reports ORDER BY id",
}


def main():
    source = ROOT / "var" / "app.db"
    conn = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    folder = ROOT / "docs" / "logs"
    folder.mkdir(parents=True, exist_ok=True)
    for name, query in QUERIES.items():
        cursor = conn.execute(query)
        rows = cursor.fetchall()
        # utf-8-sig so that spreadsheet programs read Korean correctly.
        with open(folder / f"{name}.csv", "w", newline="", encoding="utf-8-sig") as file:
            writer = csv.writer(file)
            writer.writerow([column[0] for column in cursor.description])
            writer.writerows(rows)
        print(f"{name}: {len(rows)} rows")
    conn.close()


if __name__ == "__main__":
    main()
