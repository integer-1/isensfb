"""HTTP API and static hosting of the built React app. Local use only."""

import datetime as dt
import sqlite3
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import config
from app.db.database import connect
from app.ingest.loader import ingest_bytes
from app.kpi.settings import set_target, set_threshold
from app.kpi.weekly import build_week, list_weeks
from app.web import queries

LOCAL_HOSTS = ["localhost", "127.0.0.1", "testserver"]


class ThresholdIn(BaseModel):
    normal: float
    warning: float


class TargetIn(BaseModel):
    store_id: str
    daily_target: int | None
    effective_from: dt.date


def create_app(db_path=config.DEFAULT_DB_PATH) -> FastAPI:
    app = FastAPI(title="Franchise AI Management System")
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
        return next(
            b for b in queries.data_status(conn)["batches"] if b["id"] == batch_id
        )

    @app.get("/api/settings")
    def settings(conn: Db):
        return queries.to_json(queries.settings(conn))

    @app.put("/api/settings/thresholds/{metric}")
    def update_threshold(metric: str, body: ThresholdIn, conn: Db):
        try:
            set_threshold(conn, metric, body.normal, body.warning)
        except ValueError as exc:
            raise HTTPException(400, str(exc)) from exc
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


app = create_app()
