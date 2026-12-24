"""Read a CSV file, apply the validation rules and store it in one transaction."""

import csv
import datetime as dt
import hashlib
import io
import json
import sqlite3
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from app.ingest.validator import REQUIRED_COLUMNS, Issue, RowResult, validate_row

TIMEZONE = ZoneInfo("Asia/Seoul")

RECORD_COLUMNS = (
    "store_id", "date", "customer_count", "usage_sales", "food_sales",
    "total_sales", "total_work_hours", "labor_cost", "food_cost",
    "other_cost", "target_sales", "labor_mismatch",
)


class FileRejected(Exception):
    """The whole file cannot be processed."""


def read_rows(content: bytes) -> list[tuple[int, dict]]:
    for encoding in ("utf-8-sig", "cp949"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise FileRejected("파일 인코딩을 읽을 수 없음 (UTF-8 또는 CP949)")

    reader = csv.DictReader(io.StringIO(text, newline=""), strict=True)
    try:
        header = [name.strip() for name in (reader.fieldnames or [])]
        missing = [name for name in REQUIRED_COLUMNS if name not in header]
        if missing:
            raise FileRejected(f"필수 컬럼 누락: {', '.join(missing)}")
        if len(header) != len(set(header)):
            raise FileRejected("중복된 컬럼명이 있음")
        reader.fieldnames = header
        rows = [(reader.line_num, row) for row in reader]
    except csv.Error as exc:
        raise FileRejected(f"CSV 형식 오류: {exc}") from exc
    if not rows:
        raise FileRejected("데이터 행이 없음")
    return rows


def ingest_file(conn: sqlite3.Connection, path: str | Path, source: str = "cli") -> int:
    path = Path(path)
    return ingest_bytes(conn, path.read_bytes(), path.name, source)


def ingest_bytes(
    conn: sqlite3.Connection, content: bytes, file_name: str, source: str
) -> int:
    """Process one file and return its batch id."""
    started = time.perf_counter()
    with conn:
        batch_id = conn.execute(
            "INSERT INTO ingest_batches (file_name, file_hash, source, status, started_at)"
            " VALUES (?, ?, ?, 'processed', ?)",
            (
                file_name,
                hashlib.sha256(content).hexdigest(),
                source,
                dt.datetime.now(TIMEZONE).isoformat(timespec="seconds"),
            ),
        ).lastrowid

        try:
            rows = read_rows(content)
        except FileRejected as exc:
            conn.execute(
                "UPDATE ingest_batches SET status = 'rejected', message = ? WHERE id = ?",
                (str(exc), batch_id),
            )
        else:
            _store_rows(conn, batch_id, rows)

        conn.execute(
            "UPDATE ingest_batches SET duration_ms = ? WHERE id = ?",
            (round((time.perf_counter() - started) * 1000), batch_id),
        )
    return batch_id


def _store_rows(conn: sqlite3.Connection, batch_id: int, rows: list) -> None:
    counts = dict.fromkeys(("accepted", "duplicate", "conflict", "rejected"), 0)
    amounts = dict.fromkeys(counts, 0)
    source_sales = 0
    unknown_sales_rows = 0

    for line_no, raw in rows:
        outcome, result = _store_row(conn, batch_id, line_no, raw)
        counts[outcome] += 1
        if result.total_sales is None:
            unknown_sales_rows += 1
        else:
            source_sales += result.total_sales
            amounts[outcome] += result.total_sales

    conn.execute(
        """UPDATE ingest_batches SET
               source_rows = ?, accepted_rows = ?, duplicate_rows = ?,
               conflict_rows = ?, rejected_rows = ?, source_sales = ?,
               accepted_sales = ?, duplicate_sales = ?, conflict_sales = ?,
               rejected_sales = ?, unknown_sales_rows = ?
           WHERE id = ?""",
        (
            len(rows), *counts.values(), source_sales,
            *amounts.values(), unknown_sales_rows, batch_id,
        ),
    )


def _store_row(
    conn: sqlite3.Connection, batch_id: int, line_no: int, raw: dict
) -> tuple[str, RowResult]:
    # DictReader marks surplus cells with a None key and missing cells with None values.
    if None in raw or None in raw.values():
        result = RowResult(None, [Issue("error", "column_count", "컬럼 개수 불일치")])
    else:
        result = validate_row(raw)
    record = result.record
    issues = list(result.issues)
    outcome = "rejected" if record is None else "accepted"

    if record is not None:
        store = conn.execute(
            "SELECT store_name, area_id FROM stores WHERE store_id = ?",
            (record["store_id"],),
        ).fetchone()
        existing = conn.execute(
            "SELECT * FROM daily_records WHERE store_id = ? AND date = ?",
            (record["store_id"], record["date"]),
        ).fetchone()

        if store and tuple(store) != (record["store_name"], record["area_id"]):
            outcome = "conflict"
            issues = [Issue(
                "conflict", "store_info_conflict",
                f"점포 정보 충돌: 기존 {store['store_name']}/{store['area_id']}, "
                f"입력 {record['store_name']}/{record['area_id']}",
            )]
        elif existing:
            changed = [c for c in RECORD_COLUMNS if existing[c] != record[c]]
            if changed:
                outcome = "conflict"
                detail = ", ".join(f"{c}: {existing[c]} → {record[c]}" for c in changed)
                issues = [Issue(
                    "conflict", "record_conflict",
                    f"동일 점포·일자에 다른 데이터, 기존 값 유지 ({detail})",
                )]
            else:
                outcome = "duplicate"
                issues = [Issue("duplicate", "duplicate_row", "동일한 행, 추가 저장하지 않음")]
        else:
            if not store:
                conn.execute(
                    "INSERT INTO stores (store_id, store_name, area_id) VALUES (?, ?, ?)",
                    (record["store_id"], record["store_name"], record["area_id"]),
                )
            columns = (*RECORD_COLUMNS, "batch_id")
            conn.execute(
                f"INSERT INTO daily_records ({', '.join(columns)})"
                f" VALUES ({', '.join('?' * len(columns))})",
                (*(record[c] for c in RECORD_COLUMNS), batch_id),
            )

    for issue in issues:
        conn.execute(
            "INSERT INTO ingest_issues (batch_id, line_no, severity, code, message,"
            " store_id, date, total_sales, raw) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                batch_id, line_no, issue.severity, issue.code, issue.message,
                (raw.get("store_id") or "").strip(), (raw.get("date") or "").strip(),
                result.total_sales,
                json.dumps({str(k): v for k, v in raw.items()}, ensure_ascii=False),
            ),
        )
    return outcome, result
