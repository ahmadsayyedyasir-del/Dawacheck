"""Prescription vs packs (SPEC 8.4-8.8). Pure: no I/O, no AI. Python decides; Gemini only read the text."""
import re
from dataclasses import dataclass
from difflib import SequenceMatcher

PAIR_MIN = 0.6     # below this a line is never paired
PAIR_SURE = 0.8    # at or above this the pairing is trusted

_UNIT_TO_MG = {"mg": 1.0, "g": 1000.0, "mcg": 0.001}
_SINGLE = re.compile(r"(\d+(?:\.\d+)?)(mg|g|mcg)")
_FORM_WORDS = {"tab", "tablet", "cap", "capsule", "syp", "syrup", "inj", "susp"}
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
        if not w or w in _FORM_WORDS or w in _UNITS or _NUM_UNIT.fullmatch(w):
            continue
        kept.append(w.replace(".", ""))
    return " ".join(k for k in kept if k)


def _ratio(a: str, b: str) -> float:
    if not a or not b:
        return 0.0
    return SequenceMatcher(None, a, b).ratio()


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


@dataclass(frozen=True)
class CompareResult:
    results: list[LineResult]          # in line order
    extra_pack_ids: list[int]          # NOT_ON_PRESCRIPTION, in photo order
    overall: str


# ---------- 8.6 Pairing + 8.7 Line status ----------

def _line_status(line: LineIn, pack: PackIn, brand: float, generic: float, score: float) -> str:
    if score < PAIR_SURE:
        return "CHECK_WITH_PHARMACIST"
    strength = strength_compare(line.strength, pack.strength)
    if strength == "DIFFERS":
        return "STRENGTH_DIFFERS"
    if strength == "UNCLEAR":
        return "CHECK_WITH_PHARMACIST"
    if generic >= PAIR_SURE and brand < PAIR_SURE:
        return "SAME_GENERIC_DIFFERENT_BRAND"
    return "MATCHES_READING"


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
        else:
            b, g, score = scores[(ln.id, pack_id)]
            status = _line_status(ln, pack_by_id[pack_id], b, g, score)
        if not ln.edited and ln.legibility == "unreadable":
            status = "CHECK_WITH_PHARMACIST"  # override (8.7): an unread line is never trusted
        results.append(LineResult(ln.id, pack_id, status, round(score, 2)))

    extra = [p.id for p in sorted(packs, key=lambda p: (p.image_index, p.id)) if p.id not in used_packs]
    statuses = [r.status for r in results] + ["NOT_ON_PRESCRIPTION"] * len(extra)
    statuses += [p.alert_status for p in packs] + [p.expiry_status for p in packs]
    return CompareResult(results, extra, overall_colour(statuses))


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
