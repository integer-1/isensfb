from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db.database import connect
from app.ingest.loader import ingest_file
from app.ingest.watcher import FolderWatcher
from app.kpi.settings import set_threshold
from app.main import create_app
from app.reports.builder import build_report, list_reports, refresh_reports

ROOT = Path(__file__).parents[1]
SOURCE_CSV = ROOT / "data" / "beoltoon_daily_sales_final.csv"


@pytest.fixture
def conn():
    connection = connect(":memory:")
    ingest_file(connection, SOURCE_CSV)
    yield connection
    connection.close()


def test_one_report_per_completed_week_without_duplicates(conn):
    assert refresh_reports(conn) == 4  # 12/21 is incomplete
    assert refresh_reports(conn) == 0
    assert [r["version"] for r in list_reports(conn)] == [1, 1, 1, 1]


def test_changed_result_makes_a_new_version(conn):
    refresh_reports(conn)
    set_threshold(conn, "labor_cost_rate", 20, 30)
    assert refresh_reports(conn) == 4
    assert max(r["version"] for r in list_reports(conn)) == 2


def test_report_content(conn):
    report = build_report(conn, "2026-12-14")
    assert report["overall"]["total_sales"] == 300769600
    assert (len(report["stores"]), len(report["best_stores"])) == (30, 5)
    assert report["worst_stores"][0]["store_id"] == "BT004"
    assert report["ai"]["analyzed"] == 0 and report["actions"] == []
    assert report["data_quality"]["store_sum_difference"] == 0


def test_html_download_escapes_input(tmp_path):
    with TestClient(create_app(tmp_path / "t.db")) as api:
        with open(SOURCE_CSV, "rb") as file:
            api.post("/api/upload", files={"file": ("a.csv", file)})
        api.post("/api/upload", files={"file": ("<script>.csv", b"nothing")})
        report = api.get("/api/reports").json()["reports"][0]
        response = api.get(f"/api/reports/{report['id']}/html?download=1")
    assert "attachment" in response.headers["content-disposition"]
    assert "주간 경영 보고서" in response.text and "AI 분석 결과가 없습니다" in response.text
    assert "<script>" not in response.text and "&lt;script&gt;.csv" in response.text


def test_input_folder_is_processed_and_reports_follow(tmp_path):
    inbox = tmp_path / "inbox"
    inbox.mkdir()
    (inbox / "sales.csv").write_bytes(SOURCE_CSV.read_bytes())
    (inbox / "broken.csv").write_text("a,b\n1,2\n")
    db = tmp_path / "t.db"
    watcher = FolderWatcher(db, inbox, 10**7, lambda c, rows: refresh_reports(c))

    assert watcher.scan() == 0  # first sight: the file may still be copying
    assert watcher.scan() == 2
    assert [p.name.endswith("sales.csv") for p in (inbox / "processed").iterdir()] == [True]
    assert [p.name.endswith("broken.csv") for p in (inbox / "rejected").iterdir()] == [True]
    conn = connect(db)
    assert len(list_reports(conn)) == 4
    conn.close()
