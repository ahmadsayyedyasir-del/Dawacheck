"""Demo cache: data/cache/<sha256(call_name + image bytes)>.json (SPEC 7.5)."""
import hashlib
import json
from datetime import datetime, timezone

from app import config


def cache_key(call_name: str, images: list[bytes]) -> str:
    h = hashlib.sha256(call_name.encode("utf-8"))
    for img in images:
        h.update(img)
    return h.hexdigest()


def read(key: str) -> dict | None:
    path = config.CACHE_DIR / f"{key}.json"
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def write(key: str, call_name: str, model: str, data: dict) -> None:
    config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    payload = {"call": call_name, "model": model, "created_at": datetime.now(timezone.utc).isoformat(), "data": data}
    (config.CACHE_DIR / f"{key}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def read_bytes(key: str, ext: str) -> bytes | None:
    """A saved binary answer (e.g. TTS audio): data/cache/<key>.<ext>, next to its <key>.json metadata."""
    path = config.CACHE_DIR / f"{key}.{ext}"
    try:
        return path.read_bytes() if path.is_file() else None
    except OSError:
        return None


def write_bytes(key: str, call_name: str, model: str, data: bytes, ext: str) -> None:
    config.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (config.CACHE_DIR / f"{key}.{ext}").write_bytes(data)
    meta = {"call": call_name, "model": model, "created_at": datetime.now(timezone.utc).isoformat(), "file": f"{key}.{ext}"}
    (config.CACHE_DIR / f"{key}.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
