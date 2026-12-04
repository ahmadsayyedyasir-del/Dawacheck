"""Batch normalisation and DRAP alert status (SPEC 8.1, 8.2). Pure: no I/O."""
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

# A printed label in front of the batch: "BATCH NO.", "Batch #", "B.No:", "B. No", "B/N", "LOT NO", "Lot".
# A bare leading "B" is never stripped: real batches start with B (DRAP alert 62 lists "BCL32").
_PREFIX = re.compile(
    r"^(?:BATCH\s*(?:NUMBER|NO|#)?|LOT\s*(?:NUMBER|NO|#)?|B\s*[./]\s*NO?|B\s+NO)\s*[.:#\-]*\s*"
)
_CONFUSABLE = str.maketrans({"O": "0", "I": "1", "L": "1", "S": "5", "B": "8", "Z": "2"})
MIN_CONFIDENCE = 0.6
SIMILARITY = 0.85


@dataclass(frozen=True)
class AlertBatchRef:
    alert_id: int
    batch_norm: str
    product_name: str
    batch_no: str = ""  # as printed in the alert, for the explanation only


def batch_norm(s: str | None) -> str | None:
    if s is None or not s.strip():
        return None
    s = _PREFIX.sub("", s.strip().upper(), count=1)
    s = re.sub(r"[^A-Z0-9]", "", s)
    return s or None


def confusable(s: str) -> str:
    return s.translate(_CONFUSABLE)


def _tokens(text: str | None) -> set[str]:
    if not text:
        return set()
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) >= 3}


@dataclass(frozen=True)
class AlertCheck:
    status: str                 # ALERT_MATCH | POSSIBLE_MATCH | NO_ALERT_FOUND | UNREADABLE
    alert_id: int | None
    note: str                   # plain-English reason, shown on the card


def check_batch(
    batch_no: str | None,
    confidence: float,
    brand_name: str | None,
    alert_batches: list[AlertBatchRef],
) -> AlertCheck:
    """SPEC 8.2, first rule that applies wins; ties go to the lowest alert_id. Also says why, in plain words."""
    norm = batch_norm(batch_no)
    if norm is None:
        return AlertCheck("UNREADABLE", None, "No batch number could be read from the photo, so it was not checked.")
    if confidence < MIN_CONFIDENCE:
        return AlertCheck("UNREADABLE", None,
                          f"The pack was read with low confidence ({confidence:.0%}), so batch {norm} was not checked.")
    ordered = sorted(alert_batches, key=lambda b: b.alert_id)
    for b in ordered:
        if b.batch_norm == norm:
            return AlertCheck("ALERT_MATCH", b.alert_id,
                              f"Batch {norm} is exactly the batch listed in this DRAP alert ({b.batch_no or b.batch_norm}).")
    brand = _tokens(brand_name)
    for b in ordered:
        if confusable(norm) == confusable(b.batch_norm):
            return AlertCheck("POSSIBLE_MATCH", b.alert_id,
                              f"Batch {norm} differs from alert batch {b.batch_norm} only by look-alike characters "
                              "(O/0, I/1, S/5, B/8, Z/2). Check the printed batch carefully.")
        if SequenceMatcher(None, norm, b.batch_norm).ratio() >= SIMILARITY and brand & _tokens(b.product_name):
            return AlertCheck("POSSIBLE_MATCH", b.alert_id,
                              f"Batch {norm} is very close to alert batch {b.batch_norm}, and the brand name matches "
                              "the alert product. Check the printed batch carefully.")
    return AlertCheck("NO_ALERT_FOUND", None,
                      f"Batch {norm} is not in any of the {len({b.alert_id for b in alert_batches})} DRAP alerts "
                      "saved in this app. This does not mean the medicine is safe.")


def alert_status(
    batch_no: str | None,
    confidence: float,
    brand_name: str | None,
    alert_batches: list[AlertBatchRef],
) -> tuple[str, int | None]:
    """Return (status, alert_id). See check_batch."""
    r = check_batch(batch_no, confidence, brand_name, alert_batches)
    return r.status, r.alert_id
