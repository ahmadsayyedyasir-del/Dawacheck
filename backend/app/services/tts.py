"""Urdu text-to-speech with Gemini (SPEC 7.6). speak_urdu() -> WAV bytes, or TTSUnavailable on any failure.
Gemini returns raw PCM (16-bit mono, 24 kHz per the speech-generation docs; the rate is read from the
part's mime_type, e.g. "audio/L16;codec=pcm;rate=24000"). Python's wave module wraps it as WAV."""
import hashlib
import io
import logging
import re
import threading
import time
import wave

from google import genai
from google.genai import types

from app.config import get_settings
from app.services import demo_cache

VOICE = "Kore"  # prebuilt voice from the speech-generation docs
DEFAULT_RATE = 24000
CALL = "tts"
log = logging.getLogger("dawacheck.tts")

_ARABIC = re.compile(r"[؀-ۿ]")
_LATIN_TOKEN = re.compile(r"\S*(?:https?://|www\.|[A-Za-z0-9])\S*")
_URDU_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


class TTSUnavailable(Exception):
    pass


def _urdu_only(line: str) -> str:
    """Drop English words, alert/status codes, numbers in Latin digits and URLs; keep the Urdu."""
    out = _LATIN_TOKEN.sub(" ", line)
    out = re.sub(r"\s+([،۔])", r"\1", re.sub(r"\s+", " ", out)).strip(" ،:")
    return out if _ARABIC.search(out) else ""


_URL = re.compile(r"\S*(?:https?://|www\.)\S*")


def speech_text(compare: dict | None, names: dict[int, str] | None = None) -> str:
    """What is spoken, per line: "<drug_text as confirmed>: <Urdu schedule>". The schedule is schedule_ur
    (with its Urdu warnings) minus English, status codes, Latin alert numbers and URLs. The name keeps its
    own text with URLs removed; with no name, "دوا ۱" is used. Lines with no Urdu schedule are skipped."""
    names = names or {}
    parts = []
    for n, r in enumerate((compare or {}).get("results") or [], start=1):
        lines = [u for u in (_urdu_only(s) for s in (r.get("schedule_ur") or "").splitlines()) if u]
        if not lines:
            continue
        name = re.sub(r"\s+", " ", _URL.sub(" ", names.get(r.get("line_id")) or "")).strip(" :")
        parts.append(f"{name or 'دوا ' + str(n).translate(_URDU_DIGITS)}: " + "۔ ".join(lines) + "۔")
    return "\n".join(parts)


def cache_key(model: str, text: str) -> str:
    return hashlib.sha256(f"{CALL}\n{model}\n{VOICE}\n{text}".encode("utf-8")).hexdigest()


def _rate(mime: str | None) -> int:
    m = re.search(r"rate=(\d+)", mime or "")
    return int(m[1]) if m else DEFAULT_RATE


def pcm_to_wav(pcm: bytes, rate: int = DEFAULT_RATE) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm)
    return buf.getvalue()


def _generate(model: str, text: str, api_key: str, timeout_s: float) -> bytes:
    """One Gemini TTS call with a hard wall-clock limit (same thread pattern as gemini_client)."""
    box: dict = {}

    # Keep a reference to the client for the whole call: a temporary genai.Client is garbage-collected (and its
    # HTTP connection closed) as soon as only `.models` is held, which fails with "client has been closed".
    # speech_config exists only in the v1beta API; this SDK version sends requests to v1 by default.
    client = genai.Client(api_key=api_key, http_options=types.HttpOptions(api_version="v1beta"))

    def run():
        try:
            box["resp"] = client.models.generate_content(
                model=model,
                contents=text,
                config=types.GenerateContentConfig(
                    response_modalities=["AUDIO"],
                    speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=VOICE))),
                    http_options=types.HttpOptions(timeout=int(timeout_s * 1000)),
                ),
            )
        except BaseException as e:
            box["err"] = e

    start = time.monotonic()
    t = threading.Thread(target=run, daemon=True)
    t.start()
    t.join(timeout_s)
    took = time.monotonic() - start
    if t.is_alive():
        raise TimeoutError(f"no reply in {timeout_s}s")
    if "err" in box:
        raise box["err"]
    resp = box["resp"]
    parts = (resp.candidates[0].content.parts or []) if resp.candidates and resp.candidates[0].content else []
    blob = next((p.inline_data for p in parts if p.inline_data), None)
    if not blob or not blob.data:
        raise ValueError("no audio in the reply")
    log.info("tts model=%s chars=%d latency=%.1fs status=ok", model, len(text), took)
    return pcm_to_wav(blob.data, _rate(blob.mime_type))


def speak_urdu(text: str) -> bytes:
    """WAV bytes for `text`. Cache as in SPEC 7.5: read first with DEMO_CACHE=1, always write after success,
    and replay a saved answer when Gemini fails. Raises TTSUnavailable otherwise."""
    s = get_settings()
    model = s.GEMINI_TTS_MODEL
    if not text.strip():
        raise TTSUnavailable("nothing to speak")
    if not model:
        raise TTSUnavailable("GEMINI_TTS_MODEL is not set")
    key = cache_key(model, text)
    if s.DEMO_CACHE and (saved := demo_cache.read_bytes(key, "wav")):
        return saved
    try:
        if not s.GEMINI_API_KEY:
            raise RuntimeError("GEMINI_API_KEY is not set")
        wav = _generate(model, text, s.GEMINI_API_KEY, s.GEMINI_TIMEOUT_S)
    except Exception as e:
        log.warning("tts model=%s status=error %s %s", model, type(e).__name__, getattr(e, "code", ""))
        if saved := demo_cache.read_bytes(key, "wav"):
            return saved
        raise TTSUnavailable(str(e)) from e
    try:
        demo_cache.write_bytes(key, CALL, model, wav, "wav")
    except OSError:
        log.warning("tts cache write failed")
    return wav
