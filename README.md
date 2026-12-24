# isensfb

> This project is under development.

## Overview

A management system for a franchise headquarters: it analyzes daily store results, flags stores that need attention and, in a later stage, will add AI analysis and weekly reports. All data is fictional.

## Data

`data/beoltoon_daily_sales_final.csv` holds daily sales and cost records per store. The file is UTF-8 encoded, and store names are in Korean and labeled as fictional ("가상").

- **Period:** 2026-11-23 to 2026-12-21 (29 days)
- **Stores:** 30 (`BT001`–`BT030`), 5 in each of 6 areas
- **Rows:** 870 (one per store per day)

| Column | Description |
| --- | --- |
| `date` | Business date (`YYYY-MM-DD`) |
| `store_id` | Store identifier |
| `store_name` | Store name |
| `area_id` | Area: `SEOUL`, `INCHEON`, `GYEONGGI`, `CHUNGCHEONG`, `JEOLLA`, `GYEONGSANG` |
| `customer_count` | Number of customers |
| `usage_sales` | Sales from usage fees |
| `food_sales` | Sales from food |
| `total_sales` | `usage_sales` + `food_sales` |
| `total_work_hours` | Total staff work hours |
| `labor_cost` | Labor cost (`total_work_hours` × 12,000) |
| `food_cost` | Cost of food |
| `other_cost` | Other costs |
| `target_sales` | Sales target |

Monetary values appear to be in Korean won (KRW).

## Getting Started

Requirements: Python 3.12 (managed by [uv](https://docs.astral.sh/uv/)) and Node.js 22 or later.

```bash
git clone https://github.com/integer-1/isensfb.git
cd isensfb
python3 -m pip install --user uv
python3 -m uv sync
(cd frontend && npm install && npm run build)
```

Load the initial data (or upload the CSV on the Data Management screen):

```bash
(cd backend && python3 -m uv run python -m app.cli ../data/beoltoon_daily_sales_final.csv)
```

Start the server and open http://localhost:8000:

```bash
python3 -m uv run uvicorn app.main:app --app-dir backend --port 8000
```

The server is for local use only. It has no login.

## Development

Run the API server above, then the Vite dev server in a second terminal (http://localhost:5173):

```bash
(cd frontend && npm run dev)
```

Run the tests:

```bash
python3 -m uv run pytest
```

## Project Layout

| Path | Content |
| --- | --- |
| `backend/app/ingest` | CSV validation, storage, reconciliation |
| `backend/app/kpi` | KPI formulas, weekly aggregation, alert rules, settings |
| `backend/app/web` | Read models for the screens |
| `frontend/src` | React screens |
| `tests` | Tests and exception data |

## Status

Implemented: CSV ingestion, KPI and alert calculation, and the Overview, Store Performance, Alerts, Data Management and Settings screens.

Not implemented yet: AI analysis, weekly reports, and automatic input folder detection.

## License

_TODO: Choose a license._
