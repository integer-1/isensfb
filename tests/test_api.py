from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

SOURCE_CSV = Path(__file__).parents[1] / "data" / "beoltoon_daily_sales_final.csv"


@pytest.fixture
def client(tmp_path):
    return TestClient(create_app(tmp_path / "test.db"))


def upload(client, path=SOURCE_CSV):
    with open(path, "rb") as file:
        return client.post("/api/upload", files={"file": (path.name, file, "text/csv")})


def test_empty_database(client):
    assert client.get("/api/weeks").json() == []
    assert client.get("/api/trend").json() == {"daily": [], "weekly": []}
    assert client.get("/api/data").json()["range"]["rows"] == 0


def test_upload_then_read(client):
    batch = upload(client).json()
    assert batch["accepted_rows"] == 870
    assert batch["reconciliation"]["difference"] == 0

    week = client.get("/api/weeks/2026-12-14").json()
    assert week["overall"]["total_sales"] == 300769600
    assert len(week["stores"]) == 30

    period = client.get("/api/period?start=2026-11-23&end=2026-12-21").json()
    assert period["overall"]["total_sales"] == 1254023100

    detail = client.get("/api/stores/BT001").json()
    assert len(detail["history"]) == 5 and len(detail["daily"]) == 29


def test_settings_change_applies(client):
    upload(client)
    response = client.put(
        "/api/settings/thresholds/labor_cost_rate", json={"normal": 90, "warning": 95}
    )
    assert response.status_code == 200
    week = client.get("/api/weeks/2026-12-14").json()
    assert all(s["alert"]["metrics"]["labor_cost_rate"] == "normal" for s in week["stores"])

    target = {"store_id": "BT001", "daily_target": 0, "effective_from": "2026-12-14"}
    assert client.post("/api/settings/targets", json=target).status_code == 200
    week = client.get("/api/weeks/2026-12-14").json()
    assert week["stores"][0]["kpis"]["target_achievement"] is None


def test_bad_requests_are_refused(client):
    upload(client)
    bad_order = {"normal": 40, "warning": 30}
    assert client.put(
        "/api/settings/thresholds/labor_cost_rate", json=bad_order
    ).status_code == 400
    assert client.get("/api/stores/NOPE").status_code == 404
    assert client.get("/api/period?start=2026-12-02&end=2026-12-01").status_code == 400
    foreign = client.put(
        "/api/settings/thresholds/labor_cost_rate",
        json={"normal": 25, "warning": 35},
        headers={"origin": "https://example.com"},
    )
    assert foreign.status_code == 403
