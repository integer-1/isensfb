# isensfb

## 실행 안내 (한국어)

로컬에서 실행하는 프로젝트입니다. 로그인이 없어 외부 접속 주소는 제공하지 않습니다. 모든 데이터는 가상입니다.

### 준비물

- Git, Python 3.12 이상, Node.js 22 이상
- Claude API 키 (선택: 새 AI 분석을 만들 때만 필요)
- 아래 명령은 macOS·Linux 셸 기준입니다.

### 1. 설치

```bash
git clone https://github.com/integer-1/isensfb.git
```

```bash
cd isensfb
```

```bash
python3 -m pip install --user uv
```

```bash
python3 -m uv sync
```

```bash
(cd frontend && npm install && npm run build)
```

### 2. 데이터 넣기

```bash
(cd backend && python3 -m uv run python -m app.cli ../data/beoltoon_daily_sales_final.csv)
```

### 3. 실행

```bash
python3 -m uv run uvicorn app.main:app --app-dir backend --port 8000
```

브라우저에서 http://localhost:8000 을 엽니다. 메뉴의 **필수 구현 한눈에 보기**에서 입력 현황, 점포별 성적표, 경고, AI 보고서와 근거, 오류·처리 이력을 한 화면에서 볼 수 있습니다. 종료는 `Ctrl+C`입니다.

### 4. AI 분석 켜기 (선택)

키가 없어도 KPI, 경고, 주간 보고서는 동작하며 AI 부분은 "AI 미연결"로 표시됩니다. 켜려면 `.env.example`을 복사합니다.

```bash
cp .env.example .env
```

`.env`의 `ANTHROPIC_API_KEY`에 본인 키를 넣고 서버를 다시 시작합니다. 실제 API를 호출하므로 비용이 듭니다. `.env`는 커밋하지 않습니다.

### 5. 시연 사례

정상 입력, 오류·중복, 조건 변경, AI 실패의 네 가지 사례는 [검증과 시연 안내](docs/demo.md)를 따라 합니다. 화면 위쪽의 시연 전환 버튼은 시연 서버(8001·8002번 포트)를 따로 켠 경우에만 동작합니다.

### 화면 미리보기

시연 데이터 2027-01-18 주 기준입니다. AI 분석 문장은 API 키를 켜고 생성해 저장한 결과입니다.

**Overview**

![Overview](docs/images/overview.jpg)

**필수 구현 한눈에 보기**

![필수 구현 한눈에 보기](docs/images/board.jpg)

**경고 목록과 AI 보고서** (저장된 결과를 키 없이 다시 연 화면이라 "AI 미연결" 안내가 함께 보입니다)

![경고 목록과 AI 보고서](docs/images/ai_report.jpg)

## Overview

A management system for a franchise headquarters: it analyzes daily store results, flags stores that need attention, adds AI analysis and produces weekly reports. All data is fictional.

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

## AI Analysis

The server calls the Claude API (`claude-opus-5-6`) to analyze the latest complete week: one call for the week summary and one per alerted store. KPIs and alerts are computed by the program; the model only interprets them.

1. Create an API key in the [Claude Console](https://platform.claude.com/).
2. `cp .env.example .env` and set `ANTHROPIC_API_KEY` in `.env`.
3. Restart the server.

To run without AI calls, start the server with an empty key: `ANTHROPIC_API_KEY= python3 -m uv run uvicorn app.main:app --app-dir backend --port 8000`.

It runs automatically after an upload, after a threshold or target change, and at server start. Unchanged inputs are not sent again. Each call is retried up to 3 times and recorded on the Data Management screen. Without a key the screens show that AI is not connected. API usage is billed to your Console organization.

## Weekly Reports and Input Folder

A report is generated for every completed week (Monday to Sunday) and updated as a new version when its figures, alerts, data issues or AI results change. View and download it on the Weekly Report screen.

CSV files copied into `data/inbox/` are processed automatically while the server runs, then moved to `processed/` or `rejected/`.

## Development

Run the API server above, then the Vite dev server in a second terminal (http://localhost:5173):

```bash
(cd frontend && npm run dev)
```

Run the tests:

```bash
python3 -m uv run pytest
```

Run the ten acceptance scenarios and timing measurements (rewrites `docs/test_results.md`, never calls the Claude API):

```bash
python3 -m uv run python scripts/acceptance.py
```

Export the AI call log and processing history of the local database to `docs/logs/`:

```bash
python3 -m uv run python scripts/export_logs.py
```

## Documents

Written in Korean:

- [Demonstration guide](docs/demo.md): the four demonstration cases, using `data/demo/`
- [Reconciliation](docs/reconciliation.md): store and overall totals checked against the raw CSV
- [Test results](docs/test_results.md): the ten scenarios, processing time and manual steps
- [Implemented and not implemented features](docs/features.md)
- [AI call and processing logs](docs/logs/)

## Project Layout

| Path | Content |
| --- | --- |
| `backend/app/ingest` | CSV validation, storage, reconciliation |
| `backend/app/kpi` | KPI formulas, weekly aggregation, alert rules, settings |
| `backend/app/ai` | Claude API calls, retries, stored analyses |
| `backend/app/reports` | Weekly report snapshots and HTML |
| `backend/app/web` | Read models for the screens |
| `frontend/src` | React screens |
| `tests` | Tests and exception data |
| `scripts` | Acceptance scenarios and log export |
| `docs` | Test results, feature list, logs |

## License

[MIT](LICENSE). The brand name and colour referenced in this fictional project belong to their owner and are not covered by this license.
