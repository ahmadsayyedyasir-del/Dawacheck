"""Prescription vs packs (SPEC 8.4-8.8). Pure: no I/O, no AI. Python decides; Gemini only read the text."""
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

PAIR_MIN = 0.6     # below this a line is never paired
PAIR_SURE = 0.8    # at or above this the pairing is trusted
CLEAR_MIN_CONFIDENCE = 0.9  # a line Gemini calls "clear" but is less sure of than this is treated as partial

_UNIT_TO_MG = {"mg": 1.0, "g": 1000.0, "mcg": 0.001}
_SINGLE = re.compile(r"(\d+(?:\.\d+)?)(mg|g|mcg)")
_CONC = re.compile(r"(\d+(?:\.\d+)?)(mg|g|mcg)/(\d+(?:\.\d+)?)?ml")  # liquid concentration, e.g. 2.5mg/5ml
_FORM_WORDS = {"tab", "tablet", "cap", "capsule", "syp", "syrup", "inj", "susp"}
# Hydrochloride salt suffixes printed on packs ("Levocetirizine 2HCl"); they don't change which medicine it is.
_SALT_WORDS = {"hcl", "2hcl", "hydrochloride", "dihydrochloride"}
_UNITS = {"mg", "g", "mcg", "ml"}
_NUM_UNIT = re.compile(r"\d+(?:\.\d+)?(?:mg|g|mcg|ml)?")


# ---------- 8.4 Strength ----------

def _strength_norm(s: str | None) -> str | None:
    if s is None:
        return None
    s = re.sub(r"\s+", "", s.lower())
    return s or None


def strength_compare(a: str | None, b: str | None) -> str:
    """SAME, DIFFERS or UNCLEAR. Missing on either side is UNCLEAR (decision 7)."""
    a, b = _strength_norm(a), _strength_norm(b)
    if a is None or b is None:
        return "UNCLEAR"
    ca, cb = _CONC.fullmatch(a), _CONC.fullmatch(b)
    if ca and cb:  # both liquid concentrations: compare mg per ml (2.5mg/5ml == 0.5mg/ml)
        per_a = float(ca[1]) * _UNIT_TO_MG[ca[2]] / float(ca[3] or 1)
        per_b = float(cb[1]) * _UNIT_TO_MG[cb[2]] / float(cb[3] or 1)
        return "SAME" if abs(per_a - per_b) < 1e-9 * max(per_a, per_b, 1) else "DIFFERS"
    if ca or cb:
        return "UNCLEAR"  # a concentration on one side only: never guess the volume
    combo_a, combo_b = ("/" in a or "+" in a), ("/" in b or "+" in b)
    if combo_a and combo_b:
        return "SAME" if a == b else "DIFFERS"
    if combo_a or combo_b:
        return "UNCLEAR"  # a single number on one side, a combination on the other
    ma, mb = _SINGLE.fullmatch(a), _SINGLE.fullmatch(b)
    if not ma or not mb:
        return "UNCLEAR"  # unparseable, or a bare number with no unit
    mg_a = float(ma[1]) * _UNIT_TO_MG[ma[2]]
    mg_b = float(mb[1]) * _UNIT_TO_MG[mb[2]]
    return "SAME" if abs(mg_a - mg_b) < 1e-9 * max(mg_a, mg_b, 1) else "DIFFERS"


# ---------- 8.5 Name score ----------

def name_norm(s: str | None) -> str:
    if not s:
        return ""
    words = re.sub(r"[^\w\s.]|_", " ", s.lower()).split()
    kept = []
    for w in words:
        w = w.strip(".")
        if not w or w in _FORM_WORDS or w in _SALT_WORDS or w in _UNITS or _NUM_UNIT.fullmatch(w):
            continue
        kept.append(w.replace(".", ""))
    return " ".join(k for k in kept if k)


# Prefixes that turn one medicine into a different one (an enantiomer or metabolite), e.g. esomeprazole vs
# omeprazole, levocetirizine vs cetirizine, desloratadine vs loratadine. Spelled alike, never the same medicine.
_CHIRAL_PREFIXES = ("es", "levo", "lev", "dex", "des", "ar")
# Words that make a different product out of the same name ("Panadol" vs "Panadol Extra"): a name that only
# gains one of these is not a whole-word match.
_VARIANT_WORDS = {"extra", "plus", "duo", "co", "compound", "forte", "max", "ds", "sr", "xr", "cr", "er", "xl", "la",
                  "mr", "od", "mups"}
_MIN_WORD = 4  # the shorter name needs a real word (4+ letters) to count as a whole-word match


def _prefix_variant(wa: str, wb: str) -> bool:
    """True when one word is the other with a chiral/metabolite prefix (omeprazole / esomeprazole)."""
    short, long_ = sorted((wa, wb), key=len)
    return len(short) >= 5 and any(long_ == p + short for p in _CHIRAL_PREFIXES)


def _ratio(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    wa, wb = a.split(), b.split()
    if any(_prefix_variant(x, y) for x in wa for y in wb):
        return 0.0  # a different medicine that only looks alike: never paired
    ratio = SequenceMatcher(None, a, b).ratio()
    short, long_ = (wa, wb) if len(wa) <= len(wb) else (wb, wa)
    if (any(len(w) >= _MIN_WORD for w in short) and set(short) <= set(long_)
            and not (set(long_) - set(short)) & _VARIANT_WORDS):
        # Every word of the shorter name is a whole word of the longer one ("omeprazole" in "omeprazole enteric
        # coated pellets eq to omeprazole"): a strong match. Never for part of a word or a look-alike spelling.
        return max(ratio, PAIR_SURE)
    return ratio


def name_scores(drug_text: str | None, brand: str | None, generic: str | None) -> tuple[float, float]:
    """(brand_score, generic_score). A missing name scores 0."""
    line = name_norm(drug_text)
    return _ratio(line, name_norm(brand)), _ratio(line, name_norm(generic))


# ---------- inputs / outputs ----------

@dataclass(frozen=True)
class LineIn:
    id: int
    line_no: int
    drug_text: str
    strength: str | None
    legibility: str
    edited: bool
    confidence: float = 1.0  # Gemini's confidence in the drug name on this line


def effective_legibility(legibility: str, confidence: float) -> str:
    """Gemini's own label, except that "clear" below CLEAR_MIN_CONFIDENCE counts as "partial"."""
    return "partial" if legibility == "clear" and confidence < CLEAR_MIN_CONFIDENCE else legibility


@dataclass(frozen=True)
class PackIn:
    id: int
    image_index: int
    brand_name: str | None
    generic_name: str | None
    strength: str | None
    alert_status: str
    expiry_status: str


@dataclass(frozen=True)
class LineResult:
    line_id: int
    pack_id: int | None
    status: str
    name_score: float
    reason: str = ""   # plain-English "why", built only from the values Python compared


@dataclass(frozen=True)
class CompareResult:
    results: list[LineResult]          # in line order
    extra_pack_ids: list[int]          # NOT_ON_PRESCRIPTION, in photo order
    overall: str


# ---------- 8.6 Pairing + 8.7 Line status ----------

def _pack_label(pack: PackIn) -> str:
    return pack.brand_name or pack.generic_name or f"the pack in photo {pack.image_index + 1}"


def _line_status(line: LineIn, pack: PackIn, brand: float, generic: float, score: float) -> tuple[str, str]:
    """(status, reason). Priority STRENGTH_DIFFERS > SAME_GENERIC_DIFFERENT_BRAND > MATCHES_READING (SPEC 8.7)."""
    which = "brand" if brand >= generic else "generic"
    named = pack.brand_name if which == "brand" else pack.generic_name
    name_part = f"\"{line.drug_text}\" matched the pack's {which} name \"{named}\" ({score:.0%} similar)"
    if score < PAIR_SURE:
        return "CHECK_WITH_PHARMACIST", (f"{name_part}, which is too low to be sure it is the same medicine. "
                                         "Ask a pharmacist to confirm.")
    strength = strength_compare(line.strength, pack.strength)
    rx_s, pk_s = line.strength or "not written", pack.strength or "not readable"
    if strength == "DIFFERS":
        return "STRENGTH_DIFFERS", (f"{name_part}, but the strength differs: prescription {rx_s}, pack {pk_s}. "
                                    "Do not use it until a pharmacist confirms.")
    if strength == "UNCLEAR":
        return "CHECK_WITH_PHARMACIST", (f"{name_part}, but the strengths could not be compared "
                                         f"(prescription {rx_s}, pack {pk_s}). Ask a pharmacist.")
    if generic >= PAIR_SURE and brand < PAIR_SURE and not pack.brand_name:
        return "SAME_GENERIC_DIFFERENT_BRAND", (f"{name_part} and the strength is the same ({rx_s}). No brand name "
                                                "could be read on the pack, so it was matched by the generic name "
                                                "only. Ask a pharmacist to confirm it is the right product.")
    if generic >= PAIR_SURE and brand < PAIR_SURE:
        return "SAME_GENERIC_DIFFERENT_BRAND", (f"{name_part} and the strength is the same ({rx_s}), but the brand "
                                                f"on the pack (\"{pack.brand_name or 'not readable'}\") is different "
                                                "from what was written. Ask a pharmacist if this substitute is fine.")
    return "MATCHES_READING", (f"{name_part} and the strength is the same ({rx_s} = {pk_s}). "
                               "This matches what we read; still confirm with your pharmacist.")


def compare(lines: list[LineIn], packs: list[PackIn]) -> CompareResult:
    scores = {}
    for ln in lines:
        for p in packs:
            b, g = name_scores(ln.drug_text, p.brand_name, p.generic_name)
            scores[(ln.id, p.id)] = (b, g, max(b, g))

    line_by_id = {ln.id: ln for ln in lines}
    pack_by_id = {p.id: p for p in packs}
    order = sorted(scores, key=lambda k: (-scores[k][2], line_by_id[k[0]].line_no, pack_by_id[k[1]].image_index, k[1]))
    paired: dict[int, int] = {}
    used_packs: set[int] = set()
    for line_id, pack_id in order:
        if scores[(line_id, pack_id)][2] < PAIR_MIN:
            break
        if line_id in paired or pack_id in used_packs:
            continue
        paired[line_id] = pack_id
        used_packs.add(pack_id)

    results = []
    for ln in sorted(lines, key=lambda x: (x.line_no, x.id)):
        pack_id = paired.get(ln.id)
        if pack_id is None:
            best = max((scores[(ln.id, p.id)][2] for p in packs), default=0.0)
            status, score = "NOT_FOUND_IN_PACKS", best
            reason = ("No pack photo was added." if not packs else
                      f"No pack name was close enough to \"{ln.drug_text}\" (best was {best:.0%}; "
                      f"we need at least {PAIR_MIN:.0%}). Was this medicine given to you?")
        else:
            b, g, score = scores[(ln.id, pack_id)]
            status, reason = _line_status(ln, pack_by_id[pack_id], b, g, score)
        if not (ln.drug_text or "").strip():
            status = "CHECK_WITH_PHARMACIST"  # no name at all: nothing to compare, never guessed
            reason = ("The medicine name on this prescription line could not be read, so it was not compared "
                      "with any pack. Ask a pharmacist to read the prescription.")
        elif not ln.edited and (legibility := effective_legibility(ln.legibility, ln.confidence)) != "clear":
            # override (8.7): a line that was not read clearly, and that the user did not correct, is never
            # trusted; a "partial" reading is only the model's best guess at the handwriting.
            status = "CHECK_WITH_PHARMACIST"
            word = "unreadable" if legibility == "unreadable" else "only partly readable"
            reason = (f"This prescription line was {word} and you did not correct it, so we cannot trust "
                      "the comparison. Ask a pharmacist to read the prescription.")
        results.append(LineResult(ln.id, pack_id, status, round(score, 2), reason))

    extra = [p.id for p in sorted(packs, key=lambda p: (p.image_index, p.id)) if p.id not in used_packs]
    statuses = [r.status for r in results] + ["NOT_ON_PRESCRIPTION"] * len(extra)
    statuses += [p.alert_status for p in packs] + [p.expiry_status for p in packs]
    return CompareResult(results, extra, overall_colour(statuses))


def extra_pack_reason(pack: PackIn) -> str:
    label = _pack_label(pack)
    return (f"{label[0].upper() + label[1:]} did not match any line on the prescription. "
            "Ask a pharmacist why you were given it.")


# ---------- 8.8 Overall colour ----------

RED_STATUSES = {"ALERT_MATCH", "EXPIRED", "STRENGTH_DIFFERS"}
AMBER_STATUSES = {"POSSIBLE_MATCH", "UNREADABLE", "EXPIRES_SOON", "UNKNOWN", "CHECK_WITH_PHARMACIST",
                  "NOT_FOUND_IN_PACKS", "NOT_ON_PRESCRIPTION", "SAME_GENERIC_DIFFERENT_BRAND"}


def overall_colour(statuses: list[str]) -> str:
    """RED, AMBER or GREY. Never a "safe" verdict (safety rule 1)."""
    s = set(statuses)
    if s & RED_STATUSES:
        return "RED"
    if s & AMBER_STATUSES:
        return "AMBER"
    return "GREY"
