"""Command line ingestion: python -m app.cli <file.csv> [...]"""

import argparse

from app.config import DEFAULT_DB_PATH
from app.db.database import connect
from app.ingest.loader import ingest_file
from app.ingest.reconcile import reconcile_batch, reconcile_stores


def main() -> int:
    parser = argparse.ArgumentParser(description="CSV 수집 및 검증")
    parser.add_argument("files", nargs="+")
    parser.add_argument("--db", default=DEFAULT_DB_PATH)
    args = parser.parse_args()

    conn = connect(args.db)
    failed = False
    for path in args.files:
        batch_id = ingest_file(conn, path)
        batch = conn.execute(
            "SELECT * FROM ingest_batches WHERE id = ?", (batch_id,)
        ).fetchone()
        if batch["status"] == "rejected":
            print(f"{batch['file_name']}: 처리 거부 - {batch['message']}")
            failed = True
            continue
        print(
            f"{batch['file_name']}: 입력 {batch['source_rows']}행, 저장 {batch['accepted_rows']},"
            f" 중복 {batch['duplicate_rows']}, 충돌 {batch['conflict_rows']},"
            f" 제외 {batch['rejected_rows']} ({batch['duration_ms']}ms)"
        )
        print(f"  합계 대조: {reconcile_batch(conn, batch_id)}")
    print(f"점포 합계 대조: {reconcile_stores(conn)}")
    conn.close()
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
