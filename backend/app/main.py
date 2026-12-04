"""FastAPI app: CORS, error handlers, startup (create_all + seed)."""
import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import db as dbmod
from app.config import SEED_ALERTS
from app.models import Alert
from app.routers import alerts, checks, health, report
from app.schemas import AlertIn
from app.services.gemini_client import GeminiError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

_CODES = {400: "bad_file", 404: "not_found", 422: "validation"}


def init_db() -> None:
    dbmod.Base.metadata.create_all(dbmod.engine)
    with dbmod.SessionLocal() as db:
        if db.scalar(select(func.count()).select_from(Alert)) == 0:
            seed = json.loads(SEED_ALERTS.read_text(encoding="utf-8"))
            for item in seed["alerts"]:
                alerts.add_alert(db, AlertIn.model_validate(item))
            db.commit()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="DawaCheck Rx API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(StarletteHTTPException)
async def http_error(_req: Request, exc: StarletteHTTPException):
    if isinstance(exc.detail, dict) and "error" in exc.detail:
        body = exc.detail
    else:
        body = {"error": _CODES.get(exc.status_code, "http_error"), "detail": str(exc.detail)}
    return JSONResponse(status_code=exc.status_code, content=body)


@app.exception_handler(RequestValidationError)
async def validation_error(_req: Request, exc: RequestValidationError):
    msgs = [f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()]
    return JSONResponse(status_code=422, content={"error": "validation", "detail": "; ".join(msgs)})


@app.exception_handler(GeminiError)
async def gemini_error(_req: Request, exc: GeminiError):
    return JSONResponse(status_code=exc.http_status, content={"error": exc.code, "detail": exc.detail})


for r in (health.router, checks.router, alerts.router, report.router):
    app.include_router(r, prefix="/api")
