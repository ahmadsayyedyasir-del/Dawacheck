"""The only place that calls Gemini (SPEC 7.1, 7.4): retries, fallback, timeout."""
import time
from collections.abc import Callable
from dataclasses import dataclass

import httpx
from google import genai
from google.genai import errors, types
from pydantic import BaseModel, ValidationError

from app.config import get_settings

BACKOFF_S = (1, 2, 4)
_sleep = time.sleep  # replaced in tests


class GeminiError(Exception):
    def __init__(self, http_status: int, code: str, detail: str):
        super().__init__(detail)
        self.http_status = http_status
        self.code = code
        self.detail = detail


class _Busy(Exception):
    pass


@dataclass
class GeminiResult:
    data: BaseModel
    model_id: str
    latency_ms: int


def _call_once(client: genai.Client, model: str, parts: list, prompt: str, schema: type[BaseModel], timeout_s: int):
    try:
        return client.models.generate_content(
            model=model,
            contents=[*parts, prompt],
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=schema,
                thinking_config=types.ThinkingConfig(thinking_level="low"),
                http_options=types.HttpOptions(timeout=timeout_s * 1000),
            ),
        )
    except errors.APIError as e:
        if e.code in (429, 503):
            raise _Busy() from e
        if e.code in (401, 403) or (e.code == 400 and "API key" in str(e.message)):
            raise GeminiError(502, "gemini_setup",
                              "Gemini free tier is not available for this key. Use a key from another Google project.") from e
        raise GeminiError(502, "gemini_unreachable", f"Gemini returned an error ({e.code}).") from e
    except httpx.TimeoutException as e:
        raise GeminiError(504, "gemini_timeout", "Gemini took too long. Try again.") from e
    except (httpx.TransportError, OSError) as e:
        raise GeminiError(502, "gemini_unreachable", "Can't reach Gemini. Check the internet connection.") from e


def _call_with_backoff(client, parts, prompt, schema, settings):
    """429: back off 1 s, 2 s, 4 s on the main model, then try the fallback model once."""
    for delay in (*BACKOFF_S, None):
        try:
            return _call_once(client, settings.GEMINI_MODEL, parts, prompt, schema, settings.GEMINI_TIMEOUT_S), settings.GEMINI_MODEL
        except _Busy:
            if delay is None:
                break
            _sleep(delay)
    if settings.GEMINI_FALLBACK_MODEL:
        try:
            return (_call_once(client, settings.GEMINI_FALLBACK_MODEL, parts, prompt, schema, settings.GEMINI_TIMEOUT_S),
                    settings.GEMINI_FALLBACK_MODEL)
        except _Busy:
            pass
    raise GeminiError(502, "gemini_busy", "Gemini is busy right now. Try again in a minute.")


def generate_json(
    parts: list,
    prompt: str,
    schema: type[BaseModel],
    check: Callable[[BaseModel], None] | None = None,
) -> GeminiResult:
    """Call Gemini for JSON matching `schema`. `check` raises ValueError for extra rules (e.g. image_index range).
    Invalid JSON is retried once with the error appended to the prompt."""
    settings = get_settings()
    if not settings.GEMINI_API_KEY:
        raise GeminiError(502, "gemini_setup", "GEMINI_API_KEY is not set in backend/.env.")
    client = genai.Client(api_key=settings.GEMINI_API_KEY)
    error = None
    for attempt in range(2):
        full_prompt = prompt if error is None else (
            f"{prompt}\n\nYour previous answer was invalid: {error}\nReturn JSON that matches the schema exactly."
        )
        start = time.monotonic()
        resp, model_id = _call_with_backoff(client, parts, full_prompt, schema, settings)
        latency_ms = int((time.monotonic() - start) * 1000)
        try:
            data = schema.model_validate_json(resp.text or "")
            if check:
                check(data)
            return GeminiResult(data=data, model_id=model_id, latency_ms=latency_ms)
        except (ValidationError, ValueError) as e:
            error = str(e)[:1000]
    raise GeminiError(502, "gemini_bad_json", "Gemini's answer could not be read. Try again.")
