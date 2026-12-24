"""Call the Claude API with a limited number of recorded attempts."""

import json
import time
from dataclasses import dataclass, field

import anthropic
from pydantic import ValidationError

from app.ai.schema import Analysis

MODEL = "claude-opus-5-6"
MAX_ATTEMPTS = 3
FALLBACK_BETA = "server-side-fallback-2026-07-01"

SYSTEM = """당신은 만화카페 프랜차이즈 본부 경영기획팀의 분석가입니다. 모든 데이터는 가상입니다.
입력은 프로그램이 계산한 주간 KPI와 규칙으로 판정한 경고입니다. 한국어로 작성하세요.

- observations에는 입력에서 확인되는 사실만 쓰고, 근거가 되는 지표를 metrics에 지정합니다.
- observation 하나는 한 대상만 다루고 subject에 그 대상을 지정합니다. scope 자체(전체 또는 분석 점포)는 "self", 권역은 권역 ID(예: SEOUL), 경고 점포는 alerted_stores의 store 값을 그대로 씁니다. 화면에는 그 대상의 metrics 값이 근거로 표시됩니다.
- hypotheses에는 원인에 대한 추론만 쓰고, 확인되지 않은 가설임이 드러나게 표현합니다.
- 입력에 없는 정보(날씨, 행사, 경쟁점, 상권, 직원 사정 등)를 사실처럼 쓰지 않습니다. 필요하면 checks_needed에 적습니다.
- 수치를 새로 계산하거나 추정해 쓰지 않습니다. 값이 null이면 산출할 수 없다는 뜻입니다.
- previous_week가 null이면 전주 비교를 할 수 없다고 씁니다.
- actions는 우선순위, 담당 부서 또는 역할(owner), 효과를 측정할 지표와 달성 기준을 포함합니다."""


@dataclass
class Result:
    analysis: Analysis | None = None
    error: str | None = None
    fatal: bool = False  # the same error would repeat for every other request
    model: str = MODEL
    input_tokens: int = 0
    output_tokens: int = 0
    attempts: list[dict] = field(default_factory=list)


class Unusable(Exception):
    def __init__(self, message: str, retry: bool):
        super().__init__(message)
        self.retry = retry


def default_client(api_key: str) -> anthropic.Anthropic:
    # Retries are done in analyze() so that every attempt is recorded.
    return anthropic.Anthropic(api_key=api_key, max_retries=0, timeout=180)


def _request(client, data: dict, result: Result) -> Analysis:
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM,
        messages=[{"role": "user", "content": json.dumps(data, ensure_ascii=False)}],
        output_config={
            "effort": "medium",
            "format": {"type": "json_schema", "schema": anthropic.transform_schema(Analysis)},
        },
        betas=[FALLBACK_BETA],
        fallbacks="default",
    )
    result.model = response.model
    result.input_tokens += response.usage.input_tokens
    result.output_tokens += response.usage.output_tokens
    if response.stop_reason == "refusal":
        raise Unusable("모델이 요청을 거절함", retry=False)
    if response.stop_reason != "end_turn":
        raise Unusable(f"응답이 완료되지 않음: {response.stop_reason}", retry=True)
    text = next((b.text for b in reversed(response.content) if b.type == "text"), "")
    try:
        return Analysis.model_validate_json(text)
    except ValidationError as exc:
        raise Unusable("응답 형식이 올바르지 않음", retry=True) from exc


def analyze(client, data: dict, sleep=time.sleep) -> Result:
    result = Result()
    for attempt in range(1, MAX_ATTEMPTS + 1):
        started = time.perf_counter()
        retry, wait, error = False, 2 ** attempt, None
        try:
            result.analysis = _request(client, data, result)
        except Unusable as exc:
            error, retry = str(exc), exc.retry
        except anthropic.APIStatusError as exc:
            error = f"API 오류 {exc.status_code}: {exc.message}"
            retry = exc.status_code in (408, 409, 429) or exc.status_code >= 500
            result.fatal = not retry
            header = exc.response.headers.get("retry-after", "")
            if header.isdigit():
                wait = min(int(header), 60)
        except anthropic.APIConnectionError as exc:
            error, retry = f"연결 실패: {exc}", True
        except Exception as exc:  # record anything else instead of losing the run
            error = f"{type(exc).__name__}: {exc}"
        result.attempts.append({
            "error": error,
            "duration_ms": round((time.perf_counter() - started) * 1000),
        })
        result.error = error
        if error is None or not retry or attempt == MAX_ATTEMPTS:
            break
        sleep(wait)
    return result
