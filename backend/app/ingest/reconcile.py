"""Compare input totals, excluded amounts and stored totals."""

import sqlite3


def reconcile_batch(conn: sqlite3.Connection, batch_id: int) -> dict:
    batch = conn.execute(
        "SELECT * FROM ingest_batches WHERE id = ?", (batch_id,)
    ).fetchone()
    stored = conn.execute(
        "SELECT COALESCE(SUM(total_sales), 0) FROM daily_records WHERE batch_id = ?",
        (batch_id,),
    ).fetchone()[0]
    excluded = (
        batch["duplicate_sales"] + batch["conflict_sales"] + batch["rejected_sales"]
    )
    return {
        "source_sales": batch["source_sales"],
        "duplicate_sales": batch["duplicate_sales"],
        "conflict_sales": batch["conflict_sales"],
        "rejected_sales": batch["rejected_sales"],
        "accepted_sales": batch["accepted_sales"],
        "stored_sales": stored,
        "unknown_sales_rows": batch["unknown_sales_rows"],
        "difference": batch["source_sales"] - excluded - stored,
    }


def reconcile_stores(conn: sqlite3.Connection) -> dict:
    """The sum of per-store totals must equal the overall total."""
    by_store = conn.execute(
        "SELECT COALESCE(SUM(s), 0) FROM (SELECT SUM(total_sales) AS s"
        " FROM daily_records JOIN stores USING (store_id) GROUP BY store_id)"
    ).fetchone()[0]
    overall = conn.execute(
        "SELECT COALESCE(SUM(total_sales), 0) FROM daily_records"
    ).fetchone()[0]
    return {"store_sum": by_store, "overall": overall, "difference": overall - by_store}
