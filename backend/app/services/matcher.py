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
    generic_name: str | None = None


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


# Words every pack and alert share; they say nothing about *which* medicine it is.
_GENERIC_WORDS = {"tablet", "tablets", "tab", "capsule", "capsules", "cap", "injection", "inj", "cream", "syrup",
                  "suspension", "drops", "infusion", "film", "coated", "ear", "eye", "nasal", "spray", "ophthalmic",
                  "solution", "oral", "caplets", "vaccine", "each", "contains", "ointment", "gel", "sachet", "and"}


def _name_words(*texts: str | None) -> set[str]:
    return {w for t in texts for w in _tokens(t)
            if w not in _GENERIC_WORDS and not re.fullmatch(r"\d+(?:mg|mcg|ml|g|ug|iu)?", w)}


def _product_note(brand_name: str | None, generic_name: str | None, b: "AlertBatchRef") -> str:
    """Says whether the pack's name agrees with the alert product. The status stays ALERT_MATCH either way:
    the batch is exactly listed by DRAP, and a misread name must not hide a recalled pack."""
    pack = _name_words(brand_name, generic_name)
    if not pack:
        return f" The medicine name could not be read on the pack, so also check that it is {b.product_name}."
    if _name_words(brand_name) & _name_words(b.product_name) or (
            not brand_name and pack & _name_words(b.product_name, b.generic_name)):
        return f" The name on the pack also matches the alert product ({b.product_name})."
    if pack & _name_words(b.product_name, b.generic_name):
        return (f" The medicine is the same ({generic_name or b.generic_name}) but the brand on the pack "
                f"({brand_name}) differs from the alert product ({b.product_name}). Show the pack and the DRAP "
                "alert to a pharmacist before using it.")
    return (f" But the name on the pack ({brand_name or generic_name}) does not look like the alert product "
            f"({b.product_name}). Short batch numbers can repeat between companies, so show the pack and the "
            "DRAP alert to a pharmacist before using it.")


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
    generic_name: str | None = None,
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
                              f"Batch {norm} is exactly the batch listed in this DRAP alert "
                              f"({b.batch_no or b.batch_norm})." + _product_note(brand_name, generic_name, b))
    brand = _tokens(brand_name)
    for b in ordered:
        if confusable(norm) == confusable(b.batch_norm):
            return AlertCheck("POSSIBLE_MATCH", b.alert_id,
                              f"Batch {norm} differs from alert batch {b.batch_norm} only by look-alike characters "
                              "(O/0, I/L/1, S/5, B/8, Z/2). Check the printed batch carefully.")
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
