from pathlib import Path

import pytest

from app.db.database import connect
from app.ingest.loader import ingest_file
from app.ingest.reconcile import reconcile_batch, reconcile_stores

DATA = Path(__file__).parent / "data"
SOURCE_CSV = Path(__file__).parents[1] / "data" / "beoltoon_daily_sales_final.csv"


@pytest.fixture
def conn():
    connection = connect(":memory:")
    yield connection
    connection.close()


def load(conn, name):
    batch_id = ingest_file(conn, DATA / f"{name}.csv")
    return conn.execute(
        "SELECT * FROM ingest_batches WHERE id = ?", (batch_id,)
    ).fetchone()


def codes(conn, batch):
    rows = conn.execute(
        "SELECT code FROM ingest_issues WHERE batch_id = ? ORDER BY id", (batch["id"],)
    )
    return [row["code"] for row in rows]


def record_count(conn):
    return conn.execute("SELECT COUNT(*) FROM daily_records").fetchone()[0]


@pytest.mark.parametrize("name", ["normal_1", "normal_2", "normal_3"])
def test_normal_input(conn, name):
    batch = load(conn, name)
    assert (batch["status"], batch["accepted_rows"]) == ("processed", 1)
    assert codes(conn, batch) == []


def test_duplicate_row_is_not_stored_twice(conn):
    batch = load(conn, "duplicate_rows")
    assert (batch["accepted_rows"], batch["duplicate_rows"]) == (1, 1)
    assert record_count(conn) == 1
    assert reconcile_batch(conn, batch["id"])["difference"] == 0


def test_conflict_does_not_overwrite(conn):
    batch = load(conn, "conflict_rows")
    assert (batch["accepted_rows"], batch["conflict_rows"]) == (1, 1)
    stored = conn.execute("SELECT usage_sales FROM daily_records").fetchone()[0]
    assert stored == 700000
    assert codes(conn, batch) == ["record_conflict"]


def test_zero_customers(conn):
    batch = load(conn, "zero_customers")
    assert batch["accepted_rows"] == 2
    assert codes(conn, batch) == ["sales_without_customers", "zero_customers"]


def test_missing_cost_stays_null_and_keeps_sales(conn):
    batch = load(conn, "missing_cost")
    row = conn.execute("SELECT food_cost, total_sales FROM daily_records").fetchone()
    assert (row["food_cost"], row["total_sales"]) == (None, 1000000)
    assert codes(conn, batch) == ["missing_value"]


def test_sales_mismatch_is_excluded_and_reconciled(conn):
    batch = load(conn, "sales_mismatch")
    assert (batch["accepted_rows"], batch["rejected_rows"]) == (1, 1)
    result = reconcile_batch(conn, batch["id"])
    assert result["source_sales"] == 1999999
    assert result["rejected_sales"] == 999999
    assert result["difference"] == 0


def test_labor_mismatch_is_flagged(conn):
    batch = load(conn, "labor_mismatch")
    assert conn.execute("SELECT labor_mismatch FROM daily_records").fetchone()[0] == 1
    assert codes(conn, batch) == ["labor_cost_mismatch"]


def test_invalid_rows_are_rejected(conn):
    batch = load(conn, "invalid_format")
    assert (batch["accepted_rows"], batch["rejected_rows"]) == (0, 3)
    assert codes(conn, batch) == ["invalid_date", "invalid_sales", "column_count"]
    assert batch["unknown_sales_rows"] == 1  # the column-count row


def test_missing_column_rejects_the_file(conn):
    batch = load(conn, "missing_column")
    assert batch["status"] == "rejected"
    assert "필수 컬럼 누락" in batch["message"]
    assert record_count(conn) == 0


def test_new_days_accumulate_and_store_totals_match(conn):
    for name in ("normal_1", "normal_2", "normal_3"):
        load(conn, name)
    assert record_count(conn) == 3
    result = reconcile_stores(conn)
    assert result["difference"] == 0 and result["overall"] == 3100000


def test_reloading_a_file_adds_nothing(conn):
    load(conn, "normal_1")
    batch = load(conn, "normal_1")
    assert (batch["accepted_rows"], batch["duplicate_rows"]) == (0, 1)
    assert record_count(conn) == 1


def test_initial_dataset(conn):
    batch_id = ingest_file(conn, SOURCE_CSV)
    result = reconcile_batch(conn, batch_id)
    assert record_count(conn) == 870
    assert conn.execute("SELECT COUNT(*) FROM stores").fetchone()[0] == 30
    assert conn.execute("SELECT COUNT(*) FROM ingest_issues").fetchone()[0] == 0
    assert result["difference"] == 0
    assert result["source_sales"] == result["stored_sales"]
