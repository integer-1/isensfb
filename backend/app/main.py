"""HTTP API and static hosting of the built React app. Local use only."""

import contextlib
import datetime as dt
import json
import sqlite3
import threading
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import config
from app.ai import service as ai
from app.db.database import connect
from app.ingest.loader import ingest_bytes
from app.ingest.watcher import FolderWatcher
from app.kpi.settings import set_target, set_threshold
from app.kpi.weekly import build_week, list_weeks
from app.reports.builder import list_reports, refresh_reports
from app.reports.render import render
from app.web import queries

LOCAL_HOSTS = ["localhost", "127.0.0.1", "testserver"]
# A server that cannot open its port exits within this time, before any AI call.
STARTUP_DELAY_SECONDS = 3


class ThresholdIn(BaseModel):
    normal: float
    warning: float


class TargetIn(BaseModel):
    store_id: str
    daily_target: int | None
    effective_from: dt.date


def create_app(
    db_path=config.DEFAULT_DB_PATH, client_factory=ai.default_client, inbox=None
) -> FastAPI:
    analyzer = ai.Analyzer(db_path, client_factory, on_analyzed=refresh_reports)

    def after_change(conn, new_rows=True):
        """Everything that follows new data or settings runs without user action."""
        refresh_reports(conn)
        if new_rows:
            analyzer.request()

    def catch_up():
        """Covers data loaded while the server was off."""
        conn = connect(db_path)
        try:
            after_change(conn)
        finally:
            conn.close()

    @contextlib.asynccontextmanager
    async def lifespan(app):
        timer = threading.Timer(STARTUP_DELAY_SECONDS, catch_up)
        timer.daemon = True
        timer.start()
        watcher = None
        if inbox:
            watcher = FolderWatcher(db_path, inbox, config.MAX_UPLOAD_BYTES, after_change)
            watcher.start()
        yield
        timer.cancel()
        if watcher:
            watcher.stop()

    app = FastAPI(title="Franchise AI Management System", lifespan=lifespan)
    app.state.analyzer = analyzer
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=LOCAL_HOSTS)

    @app.middleware("http")
    async def block_foreign_writes(request: Request, call_next):
        # Stops other web sites from changing data on this local server.
        origin = request.headers.get("origin")
        if request.method not in ("GET", "HEAD") and origin:
            if urlsplit(origin).hostname not in LOCAL_HOSTS:
                return JSONResponse({"detail": "허용되지 않은 요청"}, status_code=403)
        return await call_next(request)

    def database():
        conn = connect(db_path)
        try:
            yield conn
        finally:
            conn.close()

    Db = Annotated[sqlite3.Connection, Depends(database)]

    @app.get("/api/weeks")
    def weeks(conn: Db):
        return list_weeks(conn)

    @app.get("/api/weeks/{start}")
    def week(start: dt.date, conn: Db):
        return queries.to_json(build_week(conn, start))

    @app.get("/api/trend")
    def trend(conn: Db):
        return queries.trend(conn)

    @app.get("/api/period")
    def period(start: dt.date, end: dt.date, conn: Db):
        if start > end:
            raise HTTPException(400, "시작일이 종료일보다 늦음")
        return queries.to_json(queries.period(conn, start.isoformat(), end.isoformat()))

    @app.get("/api/stores/{store_id}")
    def store(store_id: str, conn: Db):
        detail = queries.store_detail(conn, store_id)
        if detail is None:
            raise HTTPException(404, "점포를 찾을 수 없음")
        return queries.to_json(detail)

    @app.get("/api/data")
    def data(conn: Db):
        return queries.data_status(conn)

    @app.post("/api/upload")
    def upload(file: UploadFile, conn: Db):
        content = file.file.read(config.MAX_UPLOAD_BYTES + 1)
        if len(content) > config.MAX_UPLOAD_BYTES:
            raise HTTPException(413, "파일이 10MB를 초과함")
        batch_id = ingest_bytes(conn, content, file.filename or "upload.csv", "upload")
        batch = next(
            b for b in queries.data_status(conn)["batches"] if b["id"] == batch_id
        )
        after_change(conn, batch["accepted_rows"])  # rejected files enter the history too
        return batch

    @app.get("/api/settings")
    def settings(conn: Db):
        return queries.to_json(queries.settings(conn))

    @app.put("/api/settings/thresholds/{metric}")
    def update_threshold(metric: str, body: ThresholdIn, conn: Db):
        try:
            set_threshold(conn, metric, body.normal, body.warning)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
        after_change(conn)
        return {"ok": True}

    @app.post("/api/settings/targets")
    def update_target(body: TargetIn, conn: Db):
        if not conn.execute(
            "SELECT 1 FROM stores WHERE store_id = ?", (body.store_id,)
        ).fetchone():
            raise HTTPException(404, "점포를 찾을 수 없음")
        try:
            set_target(conn, body.store_id, body.daily_target, body.effective_from.isoformat())
        except (ValueError, OverflowError) as exc:
            raise HTTPException(400, str(exc)) from exc
        after_change(conn)
        return {"ok": True}

    @app.get("/api/reports")
    def reports(conn: Db):
        return {"reports": list_reports(conn), "weeks": list_weeks(conn)}

    @app.get("/api/reports/{report_id}/html", response_class=HTMLResponse)
    def report_html(report_id: int, conn: Db, download: bool = False):
        row = conn.execute("SELECT * FROM reports WHERE id = ?", (report_id,)).fetchone()
        if row is None:
            raise HTTPException(404, "보고서를 찾을 수 없음")
        headers = {"Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'"}
        if download:
            name = f"weekly-report-{row['week_start']}-v{row['version']}.html"
            headers["Content-Disposition"] = f'attachment; filename="{name}"'
        html = render(json.loads(row["content"]), row["version"], row["created_at"],
                      expand=download)
        return HTMLResponse(html, headers=headers)

    @app.get("/api/ai/status")
    def ai_status():
        return ai.status(analyzer.running)

    @app.get("/api/weeks/{start}/analysis")
    def analysis(start: dt.date, conn: Db):
        return {**ai.week_analysis(conn, start.isoformat()), "ai": ai.status(analyzer.running)}

    @app.post("/api/weeks/{start}/analysis")
    def request_analysis(start: dt.date, conn: Db):
        week = start - dt.timedelta(days=start.weekday())
        if week.isoformat() not in [w["week_start"] for w in list_weeks(conn)]:
            raise HTTPException(404, "데이터가 없는 주차")
        if not analyzer.request(week.isoformat()):
            raise HTTPException(409, "AI 미연결: ANTHROPIC_API_KEY가 없음")
        return {"ok": True}

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        dist = config.FRONTEND_DIST.resolve()
        if path.startswith("api/"):
            raise HTTPException(404)
        target = (dist / path).resolve()
        if path and target.is_relative_to(dist) and target.is_file():
            return FileResponse(target)
        index = dist / "index.html"
        if not index.is_file():
            raise HTTPException(503, "화면이 빌드되지 않음: frontend에서 npm run build 실행")
        return FileResponse(index)

    return app


config.load_env()
app = create_app(inbox=config.INBOX_DIR)
