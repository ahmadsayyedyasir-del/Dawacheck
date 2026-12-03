"""Smoke test against REAL Gemini (not part of pytest). Run from backend/:
    ..\\.venv\\Scripts\\python scripts\\smoke_test.py
Never prints the API key. Uses a temporary SQLite database for the API flow."""
import logging
import sys
import tempfile
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))

from google import genai  # noqa: E402
from google.genai import types  # noqa: E402

from app.config import get_settings  # noqa: E402

FIXTURES = BACKEND / "tests" / "fixtures" / "packs"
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


def main() -> int:
    s = get_settings()
    if not s.GEMINI_API_KEY:
        print("GEMINI_API_KEY is not set in backend/.env")
        return 1
    print(f"settings: model={s.GEMINI_MODEL} fallback={s.GEMINI_FALLBACK_MODEL or '-'} "
          f"timeout={s.GEMINI_TIMEOUT_S}s total={s.GEMINI_TOTAL_S}s demo_cache={s.DEMO_CACHE}")
    s.DEMO_CACHE = False  # always hit Gemini here
    images = sorted(p for p in FIXTURES.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"))
    if not images:
        print(f"no images in {FIXTURES}")
        return 1
    ok = True

    print("\n(a) Say hi")
    client = genai.Client(api_key=s.GEMINI_API_KEY)
    hi = [say_hi(client, m) for m in (s.GEMINI_MODEL, s.GEMINI_FALLBACK_MODEL) if m]
    ok &= any(hi)  # one working model is enough: the client falls back

    print("\n(b) extract_packs per image")
    from app.services.extract import extract_packs
    from app.services.gemini_client import GeminiError
    mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
    for p in images:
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

    print("\n(c) API flow (TestClient, temporary database)")
    from fastapi.testclient import TestClient
    from app import db as dbmod
    from app.main import app
    with tempfile.TemporaryDirectory() as tmp:
        dbmod.init_engine(f"sqlite:///{(Path(tmp) / 'smoke.db').as_posix()}")
        with TestClient(app) as c:
            r = c.post("/api/checks")
            print(f"  POST /api/checks -> {r.status_code}")
            check_id = r.json()["check_id"]
            files = [("images", (p.name, p.read_bytes(), mime[p.suffix.lower()])) for p in images]
            t = time.monotonic()
            r = c.post(f"/api/checks/{check_id}/packs", files=files)
            print(f"  POST /api/checks/{check_id}/packs ({len(files)} images) -> {r.status_code} in {time.monotonic() - t:.1f}s")
            if r.status_code != 200:
                ok = False
                print(f"    body: {r.json()}")
            r = c.get(f"/api/checks/{check_id}")
            print(f"  GET /api/checks/{check_id} -> {r.status_code} model={r.json().get('model_id')}")
            for pk in r.json().get("packs", []):
                print(f"    image {pk['image_index']}: {pk['brand_name'] or pk['generic_name']} batch={pk['batch_no']} "
                      f"alert_status={pk['alert_status']} expiry_status={pk['expiry_status']}")
            if r.status_code != 200 or not r.json().get("packs"):
                ok = False
        dbmod.engine.dispose()

    print("\nRESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
