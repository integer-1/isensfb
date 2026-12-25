"""Render a saved report as one self-contained HTML file. Every value is escaped."""

from html import escape
from pathlib import Path

from app.ai.payload import AREA_NAMES

CSS_PATH = Path(__file__).with_name("report.css")
LEVELS = {"critical": "위험", "warning": "주의", "normal": "정상", "unavailable": "산출 불가"}
PRIORITIES = {"high": "높음", "medium": "보통", "low": "낮음"}
SEVERITIES = {"error": "오류(제외)", "conflict": "충돌", "duplicate": "중복", "warning": "주의"}

NA = "N/A"


def won(v):
    return NA if v is None else f"{v:,.0f}원"


def num(v):
    return NA if v is None else f"{v:,.0f}"


def pct(v):
    return NA if v is None else f"{v:.1f}%"


def growth(v):
    return "비교 불가" if v is None else f"{v:+.1f}%"


FORMATS = {"won": won, "percent": pct, "count": lambda v: NA if v is None else f"{v:,.2f}"}


class Html(str):
    """Markup produced here. Any other string is escaped."""


def text(value) -> str:
    return value if isinstance(value, Html) else escape(str(value))


def tag(name: str, *children, **attrs) -> Html:
    extra = "".join(f' {k.rstrip("_")}="{escape(str(v))}"' for k, v in attrs.items())
    return Html(f"<{name}{extra}>{''.join(text(c) for c in children)}</{name}>")


def table(headers, rows, empty="해당 없음") -> Html:
    if not rows:
        return tag("p", empty, class_="muted")
    return tag(
        "table",
        tag("thead", tag("tr", *(tag("th", h) for h in headers))),
        tag("tbody", *(tag("tr", *(tag("td", c) for c in row)) for row in rows)),
    )


def bullets(items) -> Html:
    return tag("ul", *(tag("li", i) for i in items))


def badge(level) -> Html:
    return tag("span", LEVELS[level], class_=f"badge {level}")


def area(area_id) -> str:
    return AREA_NAMES.get(area_id, area_id)


def analysis_block(item) -> Html:
    if not item or not item["analysis"]:
        reason = f" 최근 호출 실패: {item['error']}" if item and item["error"] else ""
        return tag("p", "AI 분석 결과가 없습니다." + reason, class_="muted")
    a = item["analysis"]
    observations = []
    for o in a["observations"]:
        values = [
            f"{e['subject']} · {e['label']} {FORMATS[e['unit']](e['value'])}"
            + ("" if e["previous"] is None else f" (전주 {FORMATS[e['unit']](e['previous'])})")
            for e in o["evidence"] if e.get("subject")
        ]
        observations.append(Html(text(o["description"]) + tag("div", " / ".join(values), class_="evidence")))
    parts = [
        tag("p", "분석 이후 데이터나 기준이 바뀐 이전 결과입니다.", class_="muted") if item["stale"] else Html(""),
        tag("p", a["summary"]),
        tag("h4", "관찰된 이상 징후와 근거 (확인된 사실)"), bullets(observations),
        tag("h4", "전주 대비 변화"), tag("p", a["week_over_week"]),
        tag("h4", "원인 가설 (AI 추론, 미확인)"), bullets(a["hypotheses"]),
        tag("h4", "추가 확인이 필요한 정보"), bullets(a["checks_needed"]),
        tag("p", f"모델 {item['model']} · {item['created_at']}", class_="muted"),
    ]
    return tag("div", *parts)


def store_rows(stores):
    return [
        [s["store_name"], area(s["area_id"]), badge(s["alert"]["level"]),
         won(s["kpis"]["total_sales"]), pct(s["kpis"]["target_achievement"]),
         growth(s["kpis"]["sales_growth"]), pct(s["kpis"]["operating_margin"]),
         pct(s["kpis"]["labor_cost_rate"]), pct(s["kpis"]["food_cost_rate"])]
        for s in stores
    ]


STORE_HEADERS = ["점포", "권역", "등급", "매출", "목표 달성률", "전주 대비", "운영이익률", "인건비율", "원가율"]


def rate(v) -> Html:
    """Target achievement: blue when met, red when missed."""
    if v is None:
        return Html(NA)
    return tag("span", pct(v), class_="met" if v >= 100 else "missed")


def kpi_card(label, value, note="") -> Html:
    return tag("div", tag("span", label), tag("strong", value),
               tag("small", note) if note else Html(""), class_="card")


def action_card(a) -> Html:
    return tag(
        "div",
        tag("small", f"우선순위 {PRIORITIES[a['priority']]} · {a['target']}"),
        tag("b", a["title"]),
        tag("small", f"담당: {a['owner']}"),
        tag("p", f"효과 측정: {a['success_criterion']}", class_="goal"),
        class_=f"action {a['priority']}",
    )


def highlights(report: dict, levels: list) -> list:
    """The first screen: only what is needed to decide what to do this week."""
    o, summary, quality = report["overall"], report["ai"]["summary"], report["data_quality"]
    critical = [s for s in report["alerted_stores"] if s["alert"]["level"] == "critical"]
    previous = "전주 대비 " if o["sales_growth"] is not None else ""
    if summary and summary["analysis"]:
        ai_text = [tag("p", summary["analysis"]["summary"], class_="summary")]
        if summary["stale"]:
            ai_text.insert(0, tag("p", "분석 이후 데이터나 기준이 바뀐 이전 결과입니다.", class_="muted"))
    else:
        ai_text = [tag("p", "AI 분석 결과가 없습니다.", class_="muted")]
    issues = sum(v["count"] for v in quality["issue_summary"].values())
    difference = max(abs(quality["store_sum_difference"]), abs(quality["area_sum_difference"]))
    return [
        tag("h2", "핵심 지표"),
        tag("div",
            kpi_card("가맹점 합산 매출", won(o["total_sales"]), previous + growth(o["sales_growth"])),
            kpi_card("목표 달성률", rate(o["target_achievement"])),
            kpi_card("이용 고객 수", num(o["customer_count"]), previous + growth(o["customer_growth"])),
            kpi_card("운영손익", won(o["operating_profit"]), "이익률 " + pct(o["operating_margin"])),
            kpi_card("인건비율", pct(o["labor_cost_rate"])),
            kpi_card("식음료 원가율", pct(o["food_cost_rate"])),
            kpi_card("총 점포 수", f"{len(report['stores'])}개"),
            class_="cards"),
        tag("h2", "점포 경고"),
        tag("div",
            *(kpi_card(LEVELS[level], f"{levels.count(level)}곳")
              for level in ("critical", "warning", "normal")),
            class_="cards"),
        tag("p", *(tag("span", s["store_name"], class_="badge critical") for s in critical),
            class_="chips") if critical else Html(""),
        tag("h2", "AI 요약"), *ai_text,
        tag("h2", "우선 개선과제"),
        tag("div", *(action_card(a) for a in report["actions"][:3]), class_="actions")
        if report["actions"] else tag("p", "AI 개선과제가 없습니다.", class_="muted"),
        tag("p", f"데이터 확인: 저장 {num(quality['stored_rows'])}행 · 합계 차이 {won(difference)}"
                 f" · 오류/중복 기록 {issues}건", class_="muted"),
    ]


def section(title: str, expand: bool, *children) -> Html:
    return tag("details", tag("summary", title), *children, **({"open": ""} if expand else {}))


def render(report: dict, version: int, created_at: str, expand: bool = False) -> str:
    """`expand` opens every detail section, for the downloaded file and printing."""
    o, ai, quality = report["overall"], report["ai"], report["data_quality"]
    levels = [s["alert"]["level"] for s in report["stores"]]
    previous_note = "" if o["comparable"] else " (전주와 비교 불가)"
    kpis = [
        ("가맹점 합산 매출", won(o["total_sales"]), growth(o["sales_growth"])),
        ("목표 달성률", pct(o["target_achievement"]), ""),
        ("이용 고객 수", num(o["customer_count"]), growth(o["customer_growth"])),
        ("객단가", won(o["average_ticket"]), ""),
        ("총비용", won(o["total_cost"]), ""),
        ("운영손익", won(o["operating_profit"]), ""),
        ("운영이익률", pct(o["operating_margin"]), ""),
        ("인건비", won(o["labor_cost"]), growth(o["labor_cost_growth"])),
        ("총 근무시간", num(o["total_work_hours"]), growth(o["work_hours_growth"])),
        ("인건비율", pct(o["labor_cost_rate"]), ""),
        ("식음료 원가율", pct(o["food_cost_rate"]), ""),
        ("근무시간당 매출", won(o["sales_per_work_hour"]), ""),
    ]
    reference = o.get("reference_profit")
    coverage = f"AI 분석 {ai['analyzed']}/{ai['expected']}건 반영"
    if ai["analyzed"] < ai["expected"]:
        coverage += " (일부 또는 전체 분석이 아직 없습니다)"

    hypotheses = []
    for s in report["alerted_stores"]:
        item = ai["stores"].get(s["store_id"])
        if item and item["analysis"] and not item["stale"]:
            hypotheses.append([s["store_name"], badge(s["alert"]["level"]),
                               bullets(item["analysis"]["hypotheses"])])

    head_part = [
        tag("h1", f"주간 경영 보고서: {report['week_start']} ~ {report['week_end']}"),
        tag("p", f"벌툰 (가상 데이터) · 버전 {version} · 생성 {created_at} · {coverage}", class_="muted"),
        tag("p", "일부 점포에 결측 일자가 있습니다.", class_="notice") if report["has_gaps"] else Html(""),

        *highlights(report, levels),
    ]
    sections = [
        section("1. 전체 가맹점 경영 실적 요약", expand,
            tag("p", f"점포 {len(report['stores'])}개 · 매출 {won(o['total_sales'])} (가맹본부 매출이 아닌 가맹점 합산)"
                     f" · 정상 {levels.count('normal')} / 주의 {levels.count('warning')} / 위험 {levels.count('critical')}"),
            analysis_block(ai["summary"]),
        ),
        section("2. 핵심 KPI 및 전주 대비 변화" + previous_note, expand,
            table(["지표", "값", "전주 대비"], kpis),
            tag("p", f"비용 누락으로 전체 손익 산출 불가. 참고값({reference['included_stores']}/"
                     f"{reference['total_stores']}개 점포): {won(reference['operating_profit'])}",
                class_="notice") if reference else Html(""),
        ),
        section("3. 지역별 실적 비교", expand,
            table(["권역", "매출", "목표 달성률", "전주 대비", "운영이익률", "인건비율", "원가율"], [
                [area(key), won(a["total_sales"]), pct(a["target_achievement"]), growth(a["sales_growth"]),
                 pct(a["operating_margin"]), pct(a["labor_cost_rate"]), pct(a["food_cost_rate"])]
                for key, a in report["areas"].items()
            ]),
        ),
        section("4. 점포별 실적 비교", expand,
            table(STORE_HEADERS, store_rows(report["stores"])),
        ),
        section("5. 주요 우수 및 부진 점포 (목표 달성률 기준)", expand,
            tag("h3", "우수"), table(STORE_HEADERS, store_rows(report["best_stores"])),
            tag("h3", "부진"), table(STORE_HEADERS, store_rows(report["worst_stores"])),
        ),
        section("6. 이상 점포 경고 현황", expand,
            table(["점포", "등급", "경고 사유"], [
                [s["store_name"], badge(s["alert"]["level"]),
                 bullets([r["message"] for r in s["alert"]["reasons"]])]
                for s in report["alerted_stores"]
            ], "이상 점포가 없습니다."),
        ),
        section("7. AI 원인 가설 (추론, 미확인)", expand,
            table(["점포", "등급", "원인 가설"], hypotheses, "점포별 AI 원인 가설이 없습니다."),
        ),
        section("8. 우선 개선과제 및 담당", expand,
            table(["우선순위", "대상", "개선과제", "담당", "효과 측정 기준"], [
                [PRIORITIES[a["priority"]], a["target"],
                 Html(tag("strong", a["title"]) + tag("div", a["detail"])), a["owner"], a["success_criterion"]]
                for a in report["actions"]
            ], "AI 개선과제가 없습니다."),
        ),
        section("9. 데이터 정합성 검증 결과", expand,
            table(["항목", "결과"], [
                ["저장 행 수", num(quality["stored_rows"])],
                ["저장 매출 합계", won(quality["stored_sales"])],
                ["점포 합계와의 차이", won(quality["store_sum_difference"])],
                ["권역 합계와의 차이", won(quality["area_sum_difference"])],
            ]),
        ),
        section("10. 데이터 오류 및 처리 이력", expand,
            table(["구분", "건수", "해당 매출"], [
                [SEVERITIES[key], num(v["count"]), won(v["sales"])]
                for key, v in quality["issue_summary"].items()
            ]),
            table(["파일", "행", "구분", "점포", "일자", "처리 사유"], [
                [i["file_name"], i["line_no"], SEVERITIES[i["severity"]], i["store_id"], i["date"], i["message"]]
                for i in quality["issues"]
            ], "이 주차의 오류 기록이 없습니다."),
            tag("p", f"전체 {quality['issue_total']}건 중 {len(quality['issues'])}건 표시",
                class_="muted") if quality["issue_total"] > len(quality["issues"]) else Html(""),
            Html(tag("h3", "처리 거부된 파일 (주차 구분 없음)") + table(
                ["파일", "사유", "시각"],
                [[f["file_name"], f["message"], f["started_at"]] for f in quality["rejected_files"]],
            )) if quality["rejected_files"] else Html(""),
        ),
        section("부록: 점포별 AI 분석 근거", expand,
            *(
                tag("section", tag("h3", s["store_name"], " ", badge(s["alert"]["level"])),
                    analysis_block(ai["stores"].get(s["store_id"])))
                for s in report["alerted_stores"]
            ),
        ),
    ]
    body = head_part + [section("상세보기", expand, *sections)]
    head = tag("head", Html('<meta charset="utf-8">'), tag("title", f"주간 경영 보고서 {report['week_start']}"),
               Html(f"<style>{CSS_PATH.read_text(encoding='utf-8')}</style>"))
    return "<!doctype html>" + tag("html", head, tag("body", *body), lang="ko")
