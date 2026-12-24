"""Run the ten acceptance scenarios and timing measurements, and write docs/test_results.md.

    python3 -m uv run python scripts/acceptance.py

Uses temporary databases only. The Claude API is never called: AI scenarios use a fake client.
"""

import datetime as dt
import os
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.request
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["ANTHROPIC_API_KEY"] = ""  # set before the app loads .env
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "tests")]

import anthropic
from fastapi.testclient import TestClient

from app.ai.service import run_history, run_week, week_analysis
from app.db.database import connect
from app.main import create_app
from test_ai import FakeClient, reply, status_error

SOURCE = ROOT / "data" / "beoltoon_daily_sales_final.csv"
DATA = ROOT / "tests" / "data"
WEEK = "2026-12-14"
results = []


def scenario(title, data):
    def wrap(function):
        results.append({"title": title, "data": data, "function": function})
        return function
    return wrap


def new_app(folder):
    path = Path(folder) / "test.db"
    return path, TestClient(create_app(path, client_factory=lambda key: FakeClient()))


def upload(client, path):
    with open(path, "rb") as file:
        return client.post("/api/upload", files={"file": (path.name, file, "text/csv")}).json()


def counts(batch):
    return (f"원본 {batch['source_rows']} · 저장 {batch['accepted_rows']} · 중복 {batch['duplicate_rows']}"
            f" · 충돌 {batch['conflict_rows']} · 오류 {batch['rejected_rows']}"
            f" · 금액 차이 {batch['reconciliation']['difference']:,}원")


@scenario("서로 다른 기간·점포의 정상 입력 3건", "data/demo/1~3_normal_week_*.csv")
def normal(tmp, check):
    _, client = new_app(tmp)
    for number, name in enumerate(sorted((ROOT / "data" / "demo").glob("*_normal_*.csv")), 1):
        batch = upload(client, name)
        check(f"{name.name}: {counts(batch)}",
              batch["accepted_rows"] == batch["source_rows"] > 0
              and batch["reconciliation"]["difference"] == 0)
        reports = client.get("/api/reports").json()["reports"]
        check(f"업로드 {number}회 후 주간 보고서 {len(reports)}건 (최신 {reports[0]['week_start'] if reports else '-'})",
              len(reports) == number)


@scenario("중복 입력", "tests/data/duplicate_rows.csv, conflict_rows.csv")
def duplicate(tmp, check):
    _, client = new_app(tmp)
    batch = upload(client, DATA / "duplicate_rows.csv")
    check(f"파일 안의 동일 행: {counts(batch)}", batch["accepted_rows"] == 1 and batch["duplicate_rows"] == 1)
    batch = upload(client, DATA / "duplicate_rows.csv")
    check(f"같은 파일 재업로드: {counts(batch)}", batch["accepted_rows"] == 0)
    batch = upload(client, DATA / "conflict_rows.csv")
    total = client.get("/api/period?start=2027-01-04&end=2027-01-04").json()["overall"]["total_sales"]
    check(f"값이 다른 중복: {counts(batch)}, 저장 매출은 {total:,}원 유지",
          batch["conflict_rows"] >= 1 and total == 1_000_000)


@scenario("고객 수 0", "tests/data/zero_customers.csv")
def zero(tmp, check):
    _, client = new_app(tmp)
    batch = upload(client, DATA / "zero_customers.csv")
    overall = client.get("/api/period?start=2027-01-04&end=2027-01-05").json()["overall"]
    check(f"{counts(batch)}", batch["accepted_rows"] == 2)
    check(f"객단가 {overall['average_ticket']} (화면에는 N/A)", overall["average_ticket"] is None)


@scenario("비용 누락", "tests/data/missing_cost.csv")
def missing(tmp, check):
    _, client = new_app(tmp)
    batch = upload(client, DATA / "missing_cost.csv")
    overall = client.get("/api/period?start=2027-01-04&end=2027-01-04").json()["overall"]
    check(f"{counts(batch)}", batch["accepted_rows"] == 1)
    check(f"매출 {overall['total_sales']:,}원은 유지, 운영손익 {overall['operating_profit']} (0으로 바꾸지 않음)",
          overall["total_sales"] == 1_000_000 and overall["operating_profit"] is None)


@scenario("총매출 불일치", "tests/data/sales_mismatch.csv")
def mismatch(tmp, check):
    _, client = new_app(tmp)
    batch = upload(client, DATA / "sales_mismatch.csv")
    r = batch["reconciliation"]
    check(f"{counts(batch)}", batch["accepted_rows"] == 1 and batch["rejected_rows"] == 1 and r["difference"] == 0)
    check(f"원본 {batch['source_sales']:,} = 저장 {batch['accepted_sales']:,} + 오류 {batch['rejected_sales']:,}",
          batch["source_sales"] == batch["accepted_sales"] + batch["rejected_sales"])


@scenario("기준·목표 변경 후 재계산", "본 데이터 870행, 가짜 AI")
def settings_change(tmp, check):
    path, client = new_app(tmp)
    upload(client, SOURCE)
    conn = connect(path)
    first = run_week(conn, WEEK, FakeClient())

    def week():
        return client.get(f"/api/weeks/{WEEK}").json()

    def levels():
        found = [s["alert"]["level"] for s in week()["stores"]]
        return {name: found.count(name) for name in ("normal", "warning", "critical")}

    before = levels()
    client.put("/api/settings/thresholds/labor_cost_rate", json={"normal": 26, "warning": 36})
    after = levels()
    check(f"인건비율 기준 25/35→26/36: 등급 {before} → {after}", before != after)
    calls = run_week(conn, WEEK, FakeClient())
    check(f"AI는 처음 {first}건, 변경 후 영향받은 {calls}건만 다시 분석", 0 < calls < first)
    before = week()["overall"]["target_achievement"]
    client.post("/api/settings/targets", json={"store_id": "BT001", "daily_target": 3_000_000, "effective_from": WEEK})
    after = week()["overall"]["target_achievement"]
    check(f"BT001 일 목표 변경: 전체 달성률 {before:.2f}% → {after:.2f}%", after < before)
    check(f"주간 보고서 새 버전 생성: {max(r['version'] for r in client.get('/api/reports').json()['reports'])}",
          max(r["version"] for r in client.get("/api/reports").json()["reports"]) > 1)
    conn.close()


@scenario("AI 실패와 재시도", "본 데이터, 가짜 AI (실제 API 장애는 발생시키지 않음)")
def ai_failure(tmp, check):
    path, client = new_app(tmp)
    upload(client, SOURCE)
    conn = connect(path)
    waits = []
    run_week(conn, WEEK, FakeClient(status_error(529), status_error(529)), waits.append)
    retried = [r for r in run_history(conn) if len(r["attempts"]) == 3]
    check(f"일시 오류 2회 후 성공: 3번째 시도에서 성공, 대기 {waits}초",
          len(retried) == 1 and retried[0]["status"] == "success")

    conn.execute("DELETE FROM ai_attempts")
    conn.execute("DELETE FROM ai_runs")
    conn.commit()
    run_week(conn, WEEK, FakeClient(*[status_error(529)] * 3), lambda s: None)
    failed = [r for r in run_history(conn) if r["status"] == "failed"]
    check(f"3회 모두 실패: 실패 상태와 원인 기록 ({failed[0]['error'] if failed else '-'})",
          len(failed) == 1 and len(failed[0]["attempts"]) == 3)
    again = run_week(conn, WEEK, FakeClient(), lambda s: None)
    check(f"다시 실행하면 실패한 {again}건만 재호출", again == 1)

    conn.execute("DELETE FROM ai_attempts")
    conn.execute("DELETE FROM ai_runs")
    conn.commit()
    calls = run_week(conn, WEEK, FakeClient(status_error(401, anthropic.AuthenticationError)))
    check(f"키 오류(401)는 재시도 없이 {calls}건에서 중단",
          calls == 1 and len(run_history(conn)[0]["attempts"]) == 1)
    status = client.get("/api/ai/status").json()
    check("키가 없으면 '미연결' 상태이며 결과를 만들지 않음",
          status["key_configured"] is False
          and client.post(f"/api/weeks/{WEEK}/analysis").status_code == 409)
    conn.close()


@scenario("점포 합계와 전체 합계 대사", "본 데이터 870행")
def reconciliation(tmp, check):
    _, client = new_app(tmp)
    batch = upload(client, SOURCE)
    check(f"{counts(batch)}", batch["accepted_rows"] == 870)
    result = client.get("/api/data").json()["store_reconciliation"]
    check(f"점포 합계와 전체 합계 차이 {result['difference']}원", result["difference"] == 0)
    week = client.get(f"/api/weeks/{WEEK}").json()
    stores = sum(s["kpis"]["total_sales"] for s in week["stores"])
    areas = sum(a["total_sales"] for a in week["areas"].values())
    total = week["overall"]["total_sales"]
    check(f"{WEEK} 주: 점포 {stores:,} = 권역 {areas:,} = 전체 {total:,}", stores == areas == total)


@scenario("신규 일별 데이터 누적", "본 데이터를 12/20까지와 12/21로 나눔")
def accumulation(tmp, check):
    _, client = new_app(tmp)
    header, *rows = SOURCE.read_text(encoding="utf-8-sig").splitlines()
    parts = {"until_1220.csv": [r for r in rows if not r.startswith("2026-12-21")],
             "day_1221.csv": [r for r in rows if r.startswith("2026-12-21")]}
    for name, lines in parts.items():
        (Path(tmp) / name).write_text("\n".join([header, *lines]) + "\n", encoding="utf-8")
    first = upload(client, Path(tmp) / "until_1220.csv")
    second = upload(client, Path(tmp) / "day_1221.csv")
    stored = client.get("/api/data").json()["range"]["rows"]
    check(f"{first['accepted_rows']}행 + {second['accepted_rows']}행 = 저장 {stored}행", stored == 870)
    total = client.get("/api/period?start=2026-11-23&end=2026-12-21").json()["overall"]["total_sales"]
    check(f"누적 매출 {total:,}원", total == 1_254_023_100)


@scenario("미완료 주차", "본 데이터 (12/21 하루만 있는 주)")
def incomplete(tmp, check):
    _, client = new_app(tmp)
    upload(client, SOURCE)
    week = client.get("/api/weeks/2026-12-21").json()
    reports = client.get("/api/reports").json()["reports"]
    check(f"상태 {week['status']}, 잠정 표시 {week['provisional']}", week["provisional"] is True)
    previous = client.get("/api/period?start=2026-12-14&end=2026-12-14").json()["overall"]["total_sales"]
    now = week["overall"]["total_sales"]
    growth = week["overall"]["sales_growth"]
    check(f"전주 같은 요일(월)과 비교: {growth:.2f}%", abs(growth - (now / previous - 1) * 100) < 0.01)
    check(f"보고서 {len(reports)}건, 미완료 주차 보고서는 없음",
          len(reports) == 4 and "2026-12-21" not in [r["week_start"] for r in reports])


def measure_folder_to_report():
    """Start a real server without an API key and time a file dropped into the input folder."""
    with tempfile.TemporaryDirectory() as tmp, socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
        probe.close()
        inbox = Path(tmp) / "inbox"
        env = {**os.environ, "FAMS_DB": str(Path(tmp) / "t.db"), "FAMS_INBOX": str(inbox), "ANTHROPIC_API_KEY": ""}
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app", "--app-dir", "backend", "--port", str(port)],
            cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        def reports():
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/reports", timeout=5) as response:
                return json.load(response)["reports"]

        def wait_until(condition):
            deadline = time.time() + 60
            while time.time() < deadline:
                try:
                    if condition():
                        return
                except OSError:
                    pass
                time.sleep(0.2)
            raise TimeoutError("server did not respond in time")

        try:
            wait_until(lambda: reports() == [])
            time.sleep(4)  # past the start-up pass
            times = []
            inbox.mkdir(exist_ok=True)
            start = time.perf_counter()
            shutil.copy(SOURCE, inbox / SOURCE.name)
            wait_until(lambda: len(reports()) == 4)
            times.append(time.perf_counter() - start)
        finally:
            server.terminate()
            server.wait(10)
    return times[0]


def measure_upload_to_report():
    with tempfile.TemporaryDirectory() as tmp:
        _, client = new_app(tmp)
        start = time.perf_counter()
        upload(client, SOURCE)
        assert len(client.get("/api/reports").json()["reports"]) == 4
        return time.perf_counter() - start


def recorded_ai_times():
    """Durations of the real calls already stored in the local database."""
    path = ROOT / "var" / "app.db"
    if not path.exists():
        return []
    conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    rows = conn.execute("SELECT id, started_at, duration_ms, status, input_tokens, output_tokens"
                        " FROM ai_runs ORDER BY id").fetchall()
    conn.close()
    batches = []
    for row in rows:
        start = dt.datetime.fromisoformat(row[1])
        if not batches or (start - batches[-1]["end"]).total_seconds() > 60:
            batches.append({"start": start, "end": start, "calls": 0, "ok": 0, "in": 0, "out": 0})
        batch = batches[-1]
        batch["end"] = max(batch["end"], start + dt.timedelta(milliseconds=row[2]))
        batch["calls"] += 1
        batch["ok"] += row[3] == "success"
        batch["in"] += row[4]
        batch["out"] += row[5]
    return batches


def main():
    lines = ["# 시험 결과", "",
             f"- 실행 일시: {dt.datetime.now().astimezone().isoformat(timespec='seconds')}",
             "- 실행 방법: `python3 -m uv run python scripts/acceptance.py` (임시 DB 사용, 실제 AI 호출 없음)", ""]
    summary, details, all_passed = [], [], True
    for number, item in enumerate(results, 1):
        checks = []
        with tempfile.TemporaryDirectory() as tmp:
            try:
                item["function"](tmp, lambda text, ok: checks.append((text, bool(ok))))
            except Exception as exc:
                checks.append((f"실행 중 예외: {exc!r}", False))
        passed = bool(checks) and all(ok for _, ok in checks)
        all_passed &= passed
        summary.append(f"| {number} | {item['title']} | {'통과' if passed else '**실패**'} |")
        details += ["", f"## {number}. {item['title']}", "", f"데이터: {item['data']}", ""]
        details += [f"- {'✅' if ok else '❌'} {text}" for text, ok in checks]

    upload_seconds, folder_seconds = measure_upload_to_report(), measure_folder_to_report()
    timing = ["", "## 처리 시간", "", "| 구간 | 측정값 |", "| --- | --- |",
              f"| 업로드 → 검증·저장·KPI·보고서 4건 (870행, 프로세스 내부 측정) | {upload_seconds:.2f}초 |",
              f"| 입력 폴더에 파일 복사 → 보고서 4건 (실제 서버, AI 제외) | {folder_seconds:.1f}초 |"]
    batches = recorded_ai_times()
    for index, b in enumerate(batches, 1):
        timing.append(f"| AI 분석 {index}회차 (실제 호출 기록 {b['calls']}건, 성공 {b['ok']}건, "
                      f"입력 {b['in']:,}·출력 {b['out']:,} 토큰) | {(b['end'] - b['start']).total_seconds():.0f}초 |")
    if batches:
        longest = max((b["end"] - b["start"]).total_seconds() for b in batches)
        timing += ["", f"AI를 포함한 전체 시간은 약 {folder_seconds + longest:.0f}초로 **추정**합니다. "
                   "위의 폴더 측정값과 저장된 AI 호출 기록을 더한 값이며, 한 번에 이어서 잰 값은 아닙니다. "
                   "AI 시각은 초 단위로 기록됩니다."]
    timing += ["", "## 사람 개입 횟수", "",
               "| 단계 | 횟수 |", "| --- | --- |",
               "| 입력 (업로드 1회 또는 폴더에 파일 복사 1회) | 1 |",
               "| 검증, 저장, KPI, 이상 감지, AI 분석, 주간 보고서 | 0 |", "",
               "최초 설치, API 키 설정, 서버 시작은 1회성 준비라 제외했습니다. "
               "자동 AI 분석은 최신 완료 주차만 대상이며, 이전 주차는 버튼을 눌러야 합니다."]
    lines += ["## 요약", "", "| 번호 | 시험 | 결과 |", "| --- | --- | --- |", *summary, *details, *timing]
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "test_results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(summary + timing))
    print("\n".join(l for l in details if "❌" in l))
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
