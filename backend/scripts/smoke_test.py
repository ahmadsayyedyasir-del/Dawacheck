"""Smoke test against REAL Gemini (not part of pytest). Run from backend/:
    ..\\.venv\\Scripts\\python scripts\\smoke_test.py [--per-image]
Full flow: checks -> packs (tests/fixtures/packs) -> prescription (tests/fixtures/prescriptions)
-> PUT (lines as read) -> compare -> speak (WAV saved to data/cache/smoke_test.wav).
Never prints the API key. Uses a temporary SQLite database for the API flow."""
import logging
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")  # Urdu text on a Windows console
import tempfile
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from google import genai  # noqa: E402
from google.genai import types  # noqa: E402

from app.config import get_settings  # noqa: E402

FIXTURES = BACKEND / "tests" / "fixtures" / "packs"
RX_FIXTURES = BACKEND / "tests" / "fixtures" / "prescriptions"
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".webp")
logging.basicConfig(level=logging.INFO, format="  [log] %(name)s: %(message)s")


def say_hi(client, model: str) -> bool:
    t = time.monotonic()
    try:
        r = client.models.generate_content(
            model=model, contents="Say hi",
            config=types.GenerateContentConfig(http_options=types.HttpOptions(timeout=get_settings().GEMINI_TIMEOUT_S * 1000)),
        )
        print(f"  OK   {model:<24} {time.monotonic() - t:5.1f}s  {(r.text or '').strip()[:40]!r}")
        return True
    except Exception as e:  # noqa: BLE001
        print(f"  FAIL {model:<24} {time.monotonic() - t:5.1f}s  {type(e).__name__}: {str(e)[:120]}")
        return False


def _step(name: str, r, t0: float, cached=None) -> bool:
    took = time.monotonic() - t0
    src = "" if cached is None else f"  from_cache={cached}"
    good = r.status_code == 200
    print(f"  {'OK  ' if good else 'FAIL'} {name:<32} -> {r.status_code}  {took:5.1f}s{src}")
    if not good:
        try:
            body = r.json()
            print(f"       {body.get('error')}: {body.get('detail')}")
        except ValueError:
            print(f"       {r.text[:200]}")
    return good


def full_flow(images: list[Path], mime: dict) -> bool:
    """checks -> packs -> prescription -> PUT (lines as read) -> compare -> speak (WAV saved)."""
    from fastapi.testclient import TestClient

    from app import config
    from app import db as dbmod
    from app.main import app
    from app.services import demo_cache, tts

    rx = sorted(p for p in RX_FIXTURES.iterdir() if p.suffix.lower() in IMAGE_EXT) if RX_FIXTURES.is_dir() else []
    with tempfile.TemporaryDirectory() as tmp:
        dbmod.init_engine(f"sqlite:///{(Path(tmp) / 'smoke.db').as_posix()}")
        try:
            with TestClient(app) as c:
                t = time.monotonic()
                r = c.post("/api/checks")
                if not _step("POST /checks", r, t):
                    return False
                cid = r.json()["check_id"]

                files = [("images", (p.name, p.read_bytes(), mime[p.suffix.lower()])) for p in images]
                t = time.monotonic()
                r = c.post(f"/api/checks/{cid}/packs", files=files)
                if not _step(f"POST packs ({len(files)} images)", r, t, r.json().get("cached")):
                    return False
                for pk in r.json()["packs"]:
                    print(f"       pack {pk['id']} (image {pk['image_index']}): {pk['brand_name'] or pk['generic_name']} "
                          f"{pk['strength']} batch={pk['batch_no']} alert={pk['alert_status']} expiry={pk['expiry_status']}")
                    print(f"         why alert:  {pk.get('alert_note')}")
                    print(f"         why expiry: {pk.get('expiry_note')}")

                if not rx:
                    print(f"  FAIL POST prescription               no image in {RX_FIXTURES}")
                    return False
                t = time.monotonic()
                r = c.post(f"/api/checks/{cid}/prescription",
                           files={"image": (rx[0].name, rx[0].read_bytes(), mime[rx[0].suffix.lower()])})
                if not _step(f"POST prescription ({rx[0].name})", r, t, r.json().get("cached")):
                    return False
                body = r.json()
                if body["image_issue"] != "none" or not body["lines"]:
                    print(f"  FAIL prescription read: image_issue={body['image_issue']} lines={len(body['lines'])}")
                    return False
                fields = ("drug_text", "strength", "frequency_raw", "duration_raw", "notes")
                lines = [{"id": ln["id"], **{f: ln[f] for f in fields}} for ln in body["lines"]]
                for ln in body["lines"]:
                    print(f"       line {ln['line_no']}: {ln['drug_text']} {ln['strength']} freq={ln['frequency_raw']} "
                          f"dur={ln['duration_raw']} notes={ln['notes']} legibility={ln['legibility']} "
                          f"conf={ln['confidence']}")

                t = time.monotonic()
                r = c.put(f"/api/checks/{cid}/prescription", json={"lines": lines})
                if not _step("PUT prescription (as read)", r, t):
                    return False

                t = time.monotonic()
                r = c.post(f"/api/checks/{cid}/compare")
                if not _step("POST compare (Python, no AI)", r, t):
                    return False
                cmp = r.json()
                names = {ln["id"]: ln["drug_text"] for ln in lines}
                for res in cmp["results"]:
                    print(f"       line {res['line_id']} {names.get(res['line_id'])}: {res['status']} "
                          f"(pack {res['pack_id']}, name_score {res['name_score']})")
                    print(f"         why: {res.get('reason')}")
                    print(f"         schedule: {res['schedule_ur']!r} / {res['schedule_en']!r}")
                for x in cmp["extra_packs"]:
                    print(f"       pack {x['pack_id']}: {x['status']}")
                print(f"       overall: {cmp['overall']}")

                s = get_settings()
                text = tts.speech_text(cmp, names)
                saved = demo_cache.read_bytes(tts.cache_key(s.GEMINI_TTS_MODEL, text), "wav") is not None
                t = time.monotonic()
                r = c.post(f"/api/checks/{cid}/speak")
                # /speak has no cached flag; with DEMO_CACHE off it hits Gemini and uses a saved WAV only on failure
                if not _step(f"POST speak ({s.GEMINI_TTS_MODEL or '-'})", r, t,
                             "only if Gemini failed (saved WAV exists)" if saved else False):
                    return False
                out = config.CACHE_DIR / "smoke_test.wav"
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(r.content)
                print(f"       {r.headers.get('content-type')} {len(r.content) // 1024} KB -> {out}")
                return r.headers.get("content-type") == "audio/wav" and r.content[:4] == b"RIFF"
        finally:
            dbmod.engine.dispose()


def main() -> int:
    s = get_settings()
    if not s.GEMINI_API_KEY:
        print("GEMINI_API_KEY is not set in backend/.env")
        return 1
    print(f"settings: model={s.GEMINI_MODEL} fallback={s.GEMINI_FALLBACK_MODEL or '-'} tts={s.GEMINI_TTS_MODEL or '-'} "
          f"timeout={s.GEMINI_TIMEOUT_S}s total={s.GEMINI_TOTAL_S}s demo_cache={s.DEMO_CACHE}")
    s.DEMO_CACHE = False  # always hit Gemini here
    images = sorted(p for p in FIXTURES.iterdir() if p.suffix.lower() in IMAGE_EXT)
    if not images:
        print(f"no images in {FIXTURES}")
        return 1
    ok = True

    print("\n(a) Say hi")
    client = genai.Client(api_key=s.GEMINI_API_KEY)
    hi = [say_hi(client, m) for m in (s.GEMINI_MODEL, s.GEMINI_FALLBACK_MODEL) if m]
    ok &= any(hi)  # one working model is enough: the client falls back

    mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
    # (b) costs one Gemini call per image on top of the full flow, so it is opt-in to save free-tier quota
    per_image = "--per-image" in sys.argv[1:]
    print("\n(b) extract_packs per image" + ("" if per_image else ": skipped (pass --per-image)"))
    from app.services.extract import extract_packs
    from app.services.gemini_client import GeminiError
    for p in images if per_image else []:
        t = time.monotonic()
        try:
            r = extract_packs([(p.read_bytes(), mime[p.suffix.lower()])])
            print(f"  {p.name}: model={r.model_id} {time.monotonic() - t:.1f}s issue={r.scan.image_issue}")
            for it in r.scan.items:
                print(f"    brand={it.brand_name} generic={it.generic_name} strength={it.strength} "
                      f"batch={it.batch_no} expiry={it.exp_raw} legibility={it.legibility} conf={it.confidence}")
        except GeminiError as e:
            ok = False
            print(f"  {p.name}: FAIL {e.http_status} {e.code} after {time.monotonic() - t:.1f}s")

    print("\n(c) Full API flow (TestClient, temporary database, real Gemini)")
    ok &= full_flow(images, mime)

    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
