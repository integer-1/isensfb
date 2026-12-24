"""AI flow with a fake client. No real API call is made."""

import json
from pathlib import Path
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from fastapi.testclient import TestClient

from app.ai.client import analyze
from app.ai.payload import build_inputs, evidence
from app.ai.service import run_history, run_week, week_analysis
from app.db.database import connect
from app.ingest.loader import ingest_file
from app.kpi.settings import set_threshold
from app.main import create_app

SOURCE_CSV = Path(__file__).parents[1] / "data" / "beoltoon_daily_sales_final.csv"
WEEK = "2026-12-14"
ALERTED = 18  # 15 warning + 3 critical stores in that week

ANSWER = {
    "summary": "요약", "week_over_week": "변화", "hypotheses": ["가설"],
    "checks_needed": ["확인"],
    "observations": [{"description": "관찰", "subject": "self", "metrics": ["labor_cost_rate"]}],
    "actions": [{
        "title": "과제", "detail": "내용", "priority": "high", "owner": "운영팀",
        "success_metric": "labor_cost_rate", "success_criterion": "25% 이하",
    }],
}


def reply(text=None, stop_reason="end_turn"):
    text = json.dumps(ANSWER, ensure_ascii=False) if text is None else text
    return SimpleNamespace(
        model="fake-model", stop_reason=stop_reason,
        content=[SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(input_tokens=10, output_tokens=5),
    )


def status_error(code, cls=anthropic.APIStatusError):
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    return cls(f"status {code}", response=httpx2.Response(code, request=request), body=None)


class FakeClient:
    """Plays the given outcomes in order, then keeps succeeding."""

    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.requests = []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.requests.append(kwargs)
        outcome = self.outcomes.pop(0) if self.outcomes else reply()
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


@pytest.fixture
def conn():
    connection = connect(":memory:")
    ingest_file(connection, SOURCE_CSV)
    yield connection
    connection.close()


def test_retries_then_succeeds():
    client = FakeClient(status_error(529), reply(stop_reason="max_tokens"))
    waits = []
    result = analyze(client, {}, waits.append)
    assert result.analysis.summary == "요약"
    assert [a["error"] is None for a in result.attempts] == [False, False, True]
    assert waits == [2, 4]


def test_gives_up_after_three_attempts():
    client = FakeClient(*[status_error(500)] * 5)
    result = analyze(client, {}, lambda _: None)
    assert result.analysis is None and "500" in result.error
    assert len(client.requests) == 3


@pytest.mark.parametrize("outcome", [
    status_error(401, anthropic.AuthenticationError), reply(stop_reason="refusal"),
])
def test_does_not_retry_permanent_errors(outcome):
    result = analyze(FakeClient(outcome), {}, lambda _: None)
    assert result.analysis is None and len(result.attempts) == 1


def test_invalid_output_is_not_accepted():
    client = FakeClient(*[reply('{"summary": "x"}')] * 3)
    result = analyze(client, {}, lambda _: None)
    assert result.analysis is None and len(result.attempts) == 3


def test_week_run_stores_results_and_does_not_repeat(conn):
    client = FakeClient()
    assert run_week(conn, WEEK, client) == ALERTED + 1
    assert run_week(conn, WEEK, client) == 0
    result = week_analysis(conn, WEEK)
    assert len(result["stores"]) == ALERTED
    store = result["stores"]["BT004"]
    assert not store["stale"]
    evidence = store["analysis"]["observations"][0]["evidence"][0]
    assert evidence["value"] == 34.72  # computed by the server, not by the model
    assert evidence["previous"] is not None


def test_auth_failure_stops_after_one_call(conn):
    client = FakeClient(status_error(401, anthropic.AuthenticationError))
    assert run_week(conn, WEEK, client) == 1
    history = run_history(conn)
    assert history[0]["status"] == "failed" and "401" in history[0]["error"]
    assert week_analysis(conn, WEEK)["summary"]["analysis"] is None


def test_threshold_change_reanalyzes_only_affected_stores(conn):
    client = FakeClient()
    run_week(conn, WEEK, client)
    # Only the bound quoted for critical labor cost changes: one store is critical for it.
    set_threshold(conn, "labor_cost_rate", 25, 36)
    calls = run_week(conn, WEEK, client)
    assert 0 < calls < ALERTED


def test_no_key_means_not_connected(tmp_path):
    def forbidden(key):
        raise AssertionError("must not be called")

    with TestClient(create_app(tmp_path / "t.db", forbidden)) as api:
        with open(SOURCE_CSV, "rb") as file:
            api.post("/api/upload", files={"file": ("a.csv", file)})
        body = api.get(f"/api/weeks/{WEEK}/analysis").json()
        assert body["ai"]["key_configured"] is False
        assert body["summary"]["analysis"] is None
        assert api.post(f"/api/weeks/{WEEK}/analysis").status_code == 409
        assert api.get("/api/data").json()["ai_runs"] == []


def test_upload_triggers_analysis_automatically(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    fake = FakeClient()
    app = create_app(tmp_path / "t.db", lambda key: fake)
    with TestClient(app) as api:
        with open(SOURCE_CSV, "rb") as file:
            api.post("/api/upload", files={"file": ("a.csv", file)})
        app.state.analyzer.wait()
        body = api.get(f"/api/weeks/{WEEK}/analysis").json()
    assert body["summary"]["analysis"]["summary"] == "요약"
    assert len(fake.requests) == ALERTED + 1
    assert fake.requests[0]["fallbacks"] == "default"


def test_evidence_belongs_to_the_observed_subject(conn):
    summary, *stores = build_inputs(conn, WEEK)
    data = summary["data"]
    value = lambda subject: evidence(data, subject, ["target_achievement"])[0]["value"]
    assert value("self") == 98.85
    assert value("SEOUL") == 93.51
    assert value("벌툰 가상 04호점") == 66.76
    assert evidence(data, "없는 대상", ["target_achievement"]) == []
    store = next(i for i in stores if i["scope"] == "BT004")["data"]
    area = evidence(store, "SEOUL", ["target_achievement"])[0]
    assert (area["subject"], area["value"]) == ("서울 권역", 93.51)
