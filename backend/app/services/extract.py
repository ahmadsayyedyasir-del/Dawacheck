"""extract_packs() (P2). extract_prescription() comes in P4."""
from dataclasses import dataclass

from google.genai import types
from pydantic import ValidationError

from app.config import PROMPTS_DIR, get_settings
from app.schemas import PackScan
from app.services import demo_cache
from app.services.gemini_client import generate_json


@dataclass
class PackExtraction:
    scan: PackScan
    cached: bool
    model_id: str | None
    latency_ms: int | None


def _read_prompt(name: str) -> str:
    return (PROMPTS_DIR / name).read_text(encoding="utf-8")  # read every call: editing needs no code change


def extract_packs(images: list[tuple[bytes, str]]) -> PackExtraction:
    """images: (bytes, mime) in upload order. Raises GeminiError on failure."""
    key = demo_cache.cache_key("packs", [b for b, _ in images])
    if get_settings().DEMO_CACHE and (hit := demo_cache.read(key)):
        try:
            return PackExtraction(PackScan.model_validate(hit["data"]), True, hit.get("model"), None)
        except (ValidationError, KeyError):
            pass  # broken cache file: call Gemini instead

    n = len(images)

    def check(scan: PackScan) -> None:
        for item in scan.items:
            if not 0 <= item.image_index < n:
                raise ValueError(f"image_index {item.image_index} is out of range 0..{n - 1}")

    parts = [types.Part.from_bytes(data=b, mime_type=mime) for b, mime in images]
    result = generate_json(parts, _read_prompt("packs.txt"), PackScan, check)
    demo_cache.write(key, "packs", result.model_id, result.data.model_dump())
    return PackExtraction(result.data, False, result.model_id, result.latency_ms)
