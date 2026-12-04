"""Brand -> generic lookup from a small, source-backed seed (pure, no network, no DB)."""
import json
import re
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

SEED_PATH = Path(__file__).resolve().parent.parent / "seed" / "brand_generic.json"

FUZZY_THRESHOLD = 0.85   # minimum similarity for a typo match
TIE_MARGIN = 0.03        # best must beat the closest different-generic brand by this much
MIN_FUZZY_LEN = 4        # shorter names must match exactly

_FORM_WORDS = {
    "tab", "tabs", "tablet", "tablets", "cap", "caps", "capsule", "capsules",
    "syp", "syrup", "inj", "injection", "susp", "suspension", "drops", "cream",
}


def _normalise(text: str) -> str:
    """Lowercase, drop form words, numbers and units, remove spaces and symbols."""
    tokens = re.findall(r"[a-z0-9]+", text.lower())
    kept = [t for t in tokens if t not in _FORM_WORDS and not t[0].isdigit()]
    return "".join(kept)


@lru_cache(maxsize=1)
def _table() -> dict[str, str]:
    data = json.loads(SEED_PATH.read_text(encoding="utf-8"))
    return {_normalise(e["brand"]): e["generic"] for e in data["entries"]}


def lookup_generic(brand_text: str | None) -> str | None:
    """Return the generic name for a brand, or None if not confident."""
    if not isinstance(brand_text, str):
        return None
    key = _normalise(brand_text)
    if not key:
        return None
    table = _table()
    if key in table:
        return table[key]
    if len(key) < MIN_FUZZY_LEN:
        return None
    scored = sorted(
        ((SequenceMatcher(None, key, k).ratio(), g) for k, g in table.items()),
        key=lambda x: x[0],
        reverse=True,
    )
    if not scored:
        return None
    best_ratio, best_generic = scored[0]
    if best_ratio < FUZZY_THRESHOLD:
        return None
    rivals = [r for r, g in scored if g != best_generic]
    if rivals and best_ratio - rivals[0] < TIE_MARGIN:
        return None
    return best_generic
