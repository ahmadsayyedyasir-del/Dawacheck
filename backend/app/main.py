"""FastAPI app: CORS, error handlers, startup (create_all + seed)."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import db as dbmod
from app.config import SEED_ALERTS
from app.routers import alerts, assistant, checks, health, report, drap
from app.services import alerts_store
from app.services.gemini_client import GeminiError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")

log = logging.getLogger("dawacheck")
_CODES = {400: "bad_file", 404: "not_found", 409: "duplicate", 422: "validation", 429: "too_soon"}


def init_db() -> None:
    """Create tables, add new columns to an older database, then sync the seed alerts.
    The sync runs on every start and is idempotent: editing seed/alerts.json and restarting updates the DB,
    and alerts added through the form or an import are never removed."""
    dbmod.Base.metadata.create_all(dbmod.engine)
    if added := dbmod.add_missing_columns(dbmod.engine):
        log.info("database: added columns %s", ", ".join(added))
    items = alerts_store.load_file(SEED_ALERTS)  # a broken seed file stops startup with a clear message
    with dbmod.SessionLocal() as db:
        counts = alerts_store.sync(db, items, "seed")
        db.commit()
    log.info("seed alerts: %(added)d added, %(updated)d updated, %(unchanged)d unchanged, "
             "%(kept)d kept as edited in the app", counts)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(title="DawaCheck Rx API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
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


for r in (health.router, checks.router, alerts.router, drap.router, report.router, assistant.router):
    app.include_router(r, prefix="/api")
