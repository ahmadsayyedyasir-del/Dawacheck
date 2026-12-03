"""Batch normalisation and DRAP alert status (SPEC 8.1, 8.2). Pure: no I/O."""
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

_PREFIXES = sorted(["BATCH NO", "BATCH", "B.NO", "B NO", "LOT"], key=len, reverse=True)
_CONFUSABLE = str.maketrans({"O": "0", "I": "1", "L": "1", "S": "5", "B": "8", "Z": "2"})
MIN_CONFIDENCE = 0.6
SIMILARITY = 0.85


@dataclass(frozen=True)
class AlertBatchRef:
    alert_id: int
    batch_norm: str
    product_name: str


def batch_norm(s: str | None) -> str | None:
    if s is None or not s.strip():
        return None
    s = s.strip().upper()
    for p in _PREFIXES:
        if s.startswith(p):
            s = s[len(p):]
            break
    s = re.sub(r"[^A-Z0-9]", "", s)
    return s or None


def confusable(s: str) -> str:
    return s.translate(_CONFUSABLE)


def _tokens(text: str | None) -> set[str]:
    if not text:
        return set()
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 3}


def alert_status(
    batch_no: str | None,
    confidence: float,
    brand_name: str | None,
    alert_batches: list[AlertBatchRef],
) -> tuple[str, int | None]:
    """Return (status, alert_id). First rule that applies wins; ties go to the lowest alert_id."""
    norm = batch_norm(batch_no)
    if norm is None or confidence < MIN_CONFIDENCE:
        return "UNREADABLE", None
    ordered = sorted(alert_batches, key=lambda b: b.alert_id)
    for b in ordered:
        if b.batch_norm == norm:
            return "ALERT_MATCH", b.alert_id
    brand = _tokens(brand_name)
    for b in ordered:
        if confusable(norm) == confusable(b.batch_norm):
            return "POSSIBLE_MATCH", b.alert_id
        if SequenceMatcher(None, norm, b.batch_norm).ratio() >= SIMILARITY and brand & _tokens(b.product_name):
            return "POSSIBLE_MATCH", b.alert_id
    return "NO_ALERT_FOUND", None
