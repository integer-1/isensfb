CREATE TABLE IF NOT EXISTS stores (
    store_id   TEXT PRIMARY KEY,
    store_name TEXT NOT NULL,
    area_id    TEXT NOT NULL
);

-- One row per processed input file, with the reconciliation amounts (KRW).
CREATE TABLE IF NOT EXISTS ingest_batches (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    file_name           TEXT NOT NULL,
    file_hash           TEXT NOT NULL,
    source              TEXT NOT NULL CHECK (source IN ('upload', 'folder', 'cli')),
    status              TEXT NOT NULL CHECK (status IN ('processed', 'rejected')),
    message             TEXT,
    started_at          TEXT NOT NULL,
    duration_ms         INTEGER NOT NULL DEFAULT 0,
    source_rows         INTEGER NOT NULL DEFAULT 0,
    accepted_rows       INTEGER NOT NULL DEFAULT 0,
    duplicate_rows      INTEGER NOT NULL DEFAULT 0,
    conflict_rows       INTEGER NOT NULL DEFAULT 0,
    rejected_rows       INTEGER NOT NULL DEFAULT 0,
    source_sales        INTEGER NOT NULL DEFAULT 0,
    accepted_sales      INTEGER NOT NULL DEFAULT 0,
    duplicate_sales     INTEGER NOT NULL DEFAULT 0,
    conflict_sales      INTEGER NOT NULL DEFAULT 0,
    rejected_sales      INTEGER NOT NULL DEFAULT 0,
    unknown_sales_rows  INTEGER NOT NULL DEFAULT 0
);

-- NULL means "not provided". It is never replaced with 0.
CREATE TABLE IF NOT EXISTS daily_records (
    store_id         TEXT NOT NULL REFERENCES stores (store_id),
    date             TEXT NOT NULL,
    customer_count   INTEGER,
    usage_sales      INTEGER NOT NULL,
    food_sales       INTEGER NOT NULL,
    total_sales      INTEGER NOT NULL,
    total_work_hours REAL,
    labor_cost       INTEGER,
    food_cost        INTEGER,
    other_cost       INTEGER,
    target_sales     INTEGER,
    labor_mismatch   INTEGER NOT NULL DEFAULT 0,
    batch_id         INTEGER NOT NULL REFERENCES ingest_batches (id),
    PRIMARY KEY (store_id, date)
);

-- Every excluded, duplicated, conflicting or suspicious row, with its raw values.
CREATE TABLE IF NOT EXISTS ingest_issues (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id    INTEGER NOT NULL REFERENCES ingest_batches (id),
    line_no     INTEGER,
    severity    TEXT NOT NULL CHECK (severity IN ('error', 'conflict', 'duplicate', 'warning')),
    code        TEXT NOT NULL,
    message     TEXT NOT NULL,
    store_id    TEXT,
    date        TEXT,
    total_sales INTEGER,
    raw         TEXT
);

-- Append-only setting changes; the latest one applies.
CREATE TABLE IF NOT EXISTS threshold_changes (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    metric        TEXT NOT NULL,
    normal_bound  TEXT NOT NULL,
    warning_bound TEXT NOT NULL,
    changed_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS target_changes (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    store_id       TEXT NOT NULL REFERENCES stores (store_id),
    daily_target   INTEGER,  -- NULL restores the value from the CSV
    effective_from TEXT NOT NULL,
    changed_at     TEXT NOT NULL
);

-- One run = one analysis request (the week summary or one store). scope is 'week' or a store id.
CREATE TABLE IF NOT EXISTS ai_runs (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    week_start    TEXT NOT NULL,
    scope         TEXT NOT NULL,
    status        TEXT NOT NULL CHECK (status IN ('success', 'failed')),
    error         TEXT,
    model         TEXT NOT NULL,
    input_hash    TEXT NOT NULL,
    input_tokens  INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    started_at    TEXT NOT NULL,
    duration_ms   INTEGER NOT NULL,
    content       TEXT  -- analysis JSON, only when successful
);

CREATE TABLE IF NOT EXISTS ai_attempts (
    run_id     INTEGER NOT NULL REFERENCES ai_runs (id),
    attempt_no INTEGER NOT NULL,
    error      TEXT,  -- NULL when the attempt succeeded
    duration_ms INTEGER NOT NULL,
    PRIMARY KEY (run_id, attempt_no)
);

-- Weekly report snapshots. One current report per week; older versions are kept.
CREATE TABLE IF NOT EXISTS reports (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    week_start   TEXT NOT NULL,
    version      INTEGER NOT NULL,
    data_hash    TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    content      TEXT NOT NULL,  -- JSON
    UNIQUE (week_start, version)
);
