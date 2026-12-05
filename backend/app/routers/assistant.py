"""POST /api/assistant/chat: the floating chat assistant. Stateless: it answers from the stored check, the app card
and the recent messages the browser sends; it stores nothing of the conversation.

Gemini reads and phrases. Python decides:
- the route of every message, before any Gemini call (services/assistant.py: route()):
  emergency -> fixed emergency reply; health / drug_info -> fixed "ask a pharmacist or doctor" reply;
  a photo -> the existing pack pipeline on a new pack-only check; check / app / smalltalk -> one Gemini answer,
- the short memory summary (last pack and topic) sent with the last 8 messages,
- whether Gemini's answer may be shown. A rejected answer is retried once; the fixed Python reply is used only when
  Gemini really fails (429, 503, timeout, setup) or breaks the rules twice. At most 3 Gemini calls per request."""
import json
import logging
import threading
import time
from collections import defaultdict, deque
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.datastructures import UploadFile

from app.config import PROMPTS_DIR
from app.db import get_db
from app.models import Check, Pack
from app.routers import checks as checks_router
from app.services import assistant as rules
from app.services.gemini_client import GeminiError, generate_json, new_budget

router = APIRouter()
log = logging.getLogger("dawacheck.assistant")

MAX_MESSAGE = 500
HISTORY_MESSAGES = 8      # recent messages sent to Gemini
HISTORY_CHARS = 300       # per message
RATE_LIMIT = 10           # requests per session ...
RATE_WINDOW_S = 60        # ... in this many seconds

_hits: dict[str, deque] = defaultdict(deque)
_hits_lock = threading.Lock()


def reset_rate_limit() -> None:
    with _hits_lock:
        _hits.clear()


def _rate_ok(session_id: str) -> bool:
    now = time.monotonic()
    with _hits_lock:
        q = _hits[session_id]
        while q and now - q[0] > RATE_WINDOW_S:
            q.popleft()
        if len(q) >= RATE_LIMIT:
            return False
        q.append(now)
        return True


class HistoryItem(BaseModel):
    role: Literal["user", "bot"]
    text: str = Field(max_length=5000)

    @field_validator("text")
    @classmethod
    def _cap(cls, v: str) -> str:
        return v.strip()[:HISTORY_CHARS]


class ChatIn(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)
    check_id: int | None = None
    message: str = Field("", max_length=MAX_MESSAGE)
    lang: Literal["en", "ur"] | None = None
    history: list[HistoryItem] = Field(default_factory=list, max_length=50)

    @field_validator("history")
    @classmethod
    def _last(cls, v: list[HistoryItem]) -> list[HistoryItem]:
        return v[-HISTORY_MESSAGES:]


class ChatOut(BaseModel):
    reply: str
    check_id: int | None
    source: Literal["gemini", "python", "fixed"]
    route: str


class _Answer(BaseModel):
    answer: str


def _system() -> str:
    return (PROMPTS_DIR / "assistant.txt").read_text(encoding="utf-8")


def _prompt(mode: str, lang: str, ctx: dict | None, history: list[HistoryItem], summary: str, question: str,
            card: str) -> str:
    recent = "\n".join(f"{'user' if h.role == 'user' else 'assistant'}: {h.text}" for h in history) or "(none)"
    data = f"CHECK DATA:\n{json.dumps(ctx, ensure_ascii=False)}\n\n" if mode == "check" else ""
    return (f"MODE: {mode}\nLANGUAGE: {lang}\n\nAPP CARD:\n{card}\n\n{data}MEMORY: {summary}\n"
            f"RECENT MESSAGES:\n{recent}\n\nQUESTION:\n{question}\n\nReturn JSON: {{\"answer\": \"...\"}}")


def _fallback(mode: str, ctx: dict | None, lang: str) -> str:
    return rules.python_summary(ctx, lang) if mode == "check" else rules.APP_FALLBACK[lang == "ur"]


def _phrase(mode: str, ctx: dict | None, question: str, lang: str, history: list[HistoryItem],
            budget) -> tuple[str, str]:
    """One Gemini answer, checked by Python. A rejected answer is tried once more (same budget) with the reason;
    the fixed Python reply is used only when Gemini fails or breaks the rules twice."""
    card = rules.app_card()
    summary = rules.memory_summary([h.model_dump() for h in history], ctx)
    extra = card + "\n" + "\n".join(h.text for h in history)
    prompt = _prompt(mode, lang, ctx, history, summary, question, card)
    for attempt in range(2):
        if budget.calls <= 0:
            break
        try:
            result = generate_json([], prompt, _Answer, system=_system(), budget=budget)
        except GeminiError as e:
            log.warning("assistant: gemini failed (%s), using the fixed reply", e.code)
            break
        except Exception:  # noqa: BLE001 - the chat must never break
            log.exception("assistant: unexpected error, using the fixed reply")
            break
        answer = result.data.answer.strip()
        reason = rules.validate(answer, ctx or {}, question, extra, mode)
        if reason is None:
            return answer, "gemini"
        log.info("assistant: reply rejected (%s)%s", reason, ", retrying once" if attempt == 0 else "")
        prompt += (f"\n\nYour previous answer was rejected by the app ({reason}). Answer again and follow every rule. "
                   "Use only facts from the APP CARD, CHECK DATA and RECENT MESSAGES.")
    return _fallback(mode, ctx, lang), "python"


def _answer_text(db: Session, body: ChatIn, lang: str, r: str) -> ChatOut:
    ctx = None
    if body.check_id is not None and r == "check":
        ctx = rules.build_context(checks_router.get_check(db, body.check_id))
        mode = "check"
    else:
        mode = "app" if r in ("app", "check") else "smalltalk"
    text, source = _phrase(mode, ctx, body.message.strip(), lang, body.history, new_budget())
    return ChatOut(reply=text, check_id=body.check_id, source=source, route=r)


def _answer_photo(db: Session, upload: UploadFile, body: ChatIn, lang: str) -> ChatOut:
    """A pack photo always starts a new pack-only check (an existing check and its comparison stay untouched).
    The existing pipeline reads it and decides. The reply: the answer to the user's question (if any), then the
    pack result built by a Python template. Reading and answering share one budget of 3 Gemini calls."""
    imgs = checks_router.read_images([upload], 1, 1)
    budget = new_budget()
    try:
        result = checks_router.extract_packs(imgs, budget=budget)
    except GeminiError as e:
        log.warning("assistant: photo not read (%s)", e.code)
        return ChatOut(reply=rules.PHOTO_FAILED[lang == "ur"], check_id=None, source="fixed", route="photo")
    check = Check(status="new")
    db.add(check)
    db.flush()
    packs = checks_router.save_pack_scan(db, check, result, len(imgs))
    db.refresh(check)
    ctx = rules.build_context(check)
    text = rules.python_summary(ctx, lang)
    if packs.image_issue != "none":
        # Only packs with no batch read go unchecked (decision 8, per pack); the others are checked below.
        text = ("ایک تصویر واضح نہیں۔ جس ڈبے کا بیچ نمبر نہیں پڑھا جا سکا وہ چیک نہیں ہوا: اس کی تصویر دوبارہ لیں۔\n"
                if lang == "ur" else
                "A photo is hard to read. A pack whose batch could not be read was not checked: retake that photo.\n"
                ) + text
    source = "python"
    question = body.message.strip()
    if question and ctx["packs"] and packs.image_issue == "none" and budget.calls > 0:
        answer, how = _phrase("check", ctx, question, lang, body.history, budget)
        if how == "gemini":  # a fallback would only repeat the pack result below
            text, source = f"{answer}\n\n{text}", "gemini"
    return ChatOut(reply=text, check_id=check.id, source=source, route="photo")


def _handle(db: Session, body: ChatIn, upload: UploadFile | None) -> ChatOut:
    if not _rate_ok(body.session_id):
        raise checks_router.api_error(429, "too_soon", "Too many messages. Wait a minute and try again.")
    lang = rules.detect_lang(body.message, body.lang)
    names = [n for row in db.execute(select(Pack.brand_name, Pack.generic_name).where(Pack.check_id == body.check_id))
             for n in row] if body.check_id is not None else []
    r = rules.route(body.message, has_check=body.check_id is not None, pack_names=names)
    # Safety routes come first, before any Gemini call or database read, with or without a photo.
    if r == "emergency":
        return ChatOut(reply=rules.emergency_reply(), check_id=body.check_id, source="fixed", route=r)
    if r in ("health", "drug_info"):
        return ChatOut(reply=rules.health_reply(), check_id=body.check_id, source="fixed", route=r)
    if upload is not None:
        return _answer_photo(db, upload, body, lang)
    if not body.message.strip():
        raise checks_router.api_error(422, "validation", "Type a question or add a photo.")
    return _answer_text(db, body, lang, r)


@router.post("/assistant/chat", response_model=ChatOut)
async def chat(request: Request, db: Session = Depends(get_db)):
    """JSON {session_id, check_id|null, message, lang?, history?}, or multipart with the same fields (history as a
    JSON string) plus `image`."""
    upload = None
    try:
        if request.headers.get("content-type", "").startswith("multipart/form-data"):
            form = await request.form()
            raw = {k: form.get(k) for k in ("session_id", "check_id", "message", "lang") if form.get(k) not in (None, "")}
            if form.get("history"):
                raw["history"] = json.loads(form.get("history"))
            image = form.get("image")
            if isinstance(image, UploadFile) and image.filename:
                upload = image
            elif image is not None:
                raise checks_router.api_error(400, "bad_file", "No photo was uploaded.")
        else:
            raw = await request.json()
            if not isinstance(raw, dict):
                raise ValueError
        body = ChatIn.model_validate(raw)
    except ValidationError as e:
        msgs = [f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in e.errors()]
        raise checks_router.api_error(422, "validation", "; ".join(msgs)) from e
    except ValueError as e:
        raise checks_router.api_error(422, "validation", "Send JSON or a multipart form.") from e
    return await run_in_threadpool(_handle, db, body, upload)
