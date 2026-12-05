"""Chat assistant rules. Gemini only phrases; everything here is plain Python and decides:
- the route of every message (emergency, health, drug_info, check, app, smalltalk), before any Gemini call,
- the fixed replies for emergency, health and medicine-information questions (no Gemini call),
- the context Gemini may use: the stored check (no patient data: the app never extracts any), the app card, the
  last chat messages and a short Python-built summary of them,
- whether Gemini's reply may be shown (the validator).
The chat never says "safe" and never presents NO_ALERT_FOUND as proof of anything (SPEC 1, chat exception)."""
import difflib
import json
import re
from datetime import date

from app.config import PROMPTS_DIR

from app.models import Check
from app.services.report import pack_status

HEALTH_EN = "I can't tell this, please ask a pharmacist or doctor."
HEALTH_UR = "میں یہ نہیں بتا سکتا، براہِ کرم فارماسسٹ یا ڈاکٹر سے پوچھیں۔"

EMERGENCY_EN = ("This may be an emergency. Call 1122 now or go to the nearest hospital emergency. "
                "Tell the doctor which medicine was taken.")
EMERGENCY_UR = "یہ ایمرجنسی ہو سکتی ہے۔ ابھی 1122 پر کال کریں یا قریبی ہسپتال کی ایمرجنسی جائیں۔ ڈاکٹر کو بتائیں کہ کون سی دوا لی گئی۔"
APP_FALLBACK = (
    "DawaCheck reads the photos of your medicine packs and prescription. It checks each batch number against "
    "verified DRAP alerts and reads the expiry date. It does not give medical advice. Add your photos on "
    "Check medicines, or send a pack photo here.",
    "ڈوا چیک آپ کی دواؤں کے ڈبوں اور نسخے کی تصویریں پڑھتا ہے۔ یہ ہر بیچ نمبر کو تصدیق شدہ ڈریپ الرٹس سے ملاتا ہے "
    "اور میعاد کی تاریخ پڑھتا ہے۔ یہ طبی مشورہ نہیں دیتا۔ \"دوائیں چیک کریں\" پر تصویریں لگائیں، یا یہاں ڈبے کی تصویر بھیجیں۔",
)
NO_PACKS = ("This check has no pack photos yet. Send a photo of the pack.",
            "اس چیک میں ابھی کسی ڈبے کی تصویر نہیں۔ ڈبے کی تصویر بھیجیں۔")
PHOTO_FAILED = ("I could not read the photo right now. Try again in a minute, or use Check medicines.",
                "ابھی تصویر نہیں پڑھی جا سکی۔ ایک منٹ بعد دوبارہ کوشش کریں، یا \"دوائیں چیک کریں\" استعمال کریں۔")

# ---------------------------------------------------------------- health questions (checked first)

_HEALTH = re.compile("|".join([
    # English
    r"\bhealth(y|ier)?\b", r"\bsafe(ly|ty)?\b", r"\bunsafe\b", r"\bdos(e|es|age|ing)\b",
    r"\bhow (many|much|often)\b.*\b(take|have|eat|give)\b", r"\b(can|should|may|could) (i|we|he|she|my \w+) (take|have|eat|give|stop)\b",
    r"\b(can|should|may|could) (i|we|he|she|my \w+) use (it|this|these|them|the|my)? ?(medicine|tablets?|pills?|syrup|dawa)",
    r"\b(increase|decrease|double|reduce|skip|stop|halve|change)\b.*\b(dose|tablets?|pills?|medicines?|capsules?)\b",
    r"\bside[- ]?effects?\b", r"\bdiagnos", r"\bdisease\b", r"\billness\b", r"\bsymptoms?\b", r"\bdo i have\b",
    r"\b(treat|treats|treatment|cure|cures)\b", r"\bpregnan", r"\bbreast[- ]?feed", r"\ballerg", r"\balcohol\b",
    r"\bgood for (me|my|you|him|her|kids?|children)\b", r"\bbad for\b", r"\bharmful\b", r"\bwork for\b",
    # Roman Urdu
    r"\b(sehat|sehet|sehhat|sihat|sihhat|sehaat|sahat)\b", r"\bkh[ou]+r[ae]+k\b", r"\bkitni (goli|golian|goliyan|dawa|dafa|bar)\b",
    r"\bkitn[ia] (khani|leni|lun|loon|khaun|khaon)\b", r"\bkha (sakta|sakti|sakte|lun|loon|skta|skti)\b",
    r"\b(khani|leni|khana|lena) (chahiye|chahye|chaiye)\b", r"\bb[ie]+m[ae]+ri\b", r"\bil+a+j\b", r"\bfa[iy]+da\b",
    r"\bnuq?k?s[ae]+n\b", r"\bmeh?fooz\b", r"\bmahfooz\b", r"\btheek ho (jaun|jaunga|jaungi|jaye)\b",
    # Urdu
    "صحت", "خوراک", "کتنی گولی", "کتنی گولیاں", "بیماری", "علاج", "فائدہ", "نقصان", "کھا سکتا", "کھا سکتی",
    "کھا سکتے", "تشخیص", "محفوظ", "حمل", "کھانی چاہیے", "لینی چاہیے", "سائیڈ ایفیکٹ", "مضر",
]), re.IGNORECASE)


def is_health_question(message: str) -> bool:
    return bool(_HEALTH.search(message or ""))


# ---------------------------------------------------------------- routing (Python decides, before Gemini)

_EMERGENCY = re.compile("|".join([
    r"\bchest pain\b", r"\b(can'?t|cannot|can not|unable to|difficulty|trouble) breath", r"\bshort(ness)? of breath\b",
    r"\bnot breathing\b", r"\bunconscious\b", r"\bfaint(ed|ing)?\b", r"\bpassed out\b", r"\bseizures?\b",
    r"\bconvulsion", r"\bover ?dos(e|ed)\b", r"\btook too many\b", r"\bswallowed\b", r"\bpoison", r"\bbleeding\b",
    r"\bvomit(ing)? blood\b", r"\bsuicid", r"\bkill (myself|himself|herself)\b", r"\bswollen (throat|face|tongue)\b",
    r"\bsee?ne? (mein|me|main) dard\b", r"\bsaa?ns (nahi|nai|nahin|ruk|nhi|band)", r"\bbe ?hosh\b", r"\bdora\b",
    r"\bdaura\b", r"\bzeh?[ae]r\b", r"\bkhoo?n (aa|beh|ki ult|nikal)", r"\bzyada goli(yan|an)? kha",
    r"\bkhud ?kushi\b",
    "سینے میں درد", "سانس نہیں", "سانس رک", "سانس بند", "بے ہوش", "بیہوش", "دورہ", "زہر", "خون آ", "خون بہ",
    "خون کی الٹی", "زیادہ گولیاں کھا", "خودکشی",
]), re.IGNORECASE)

# Words that belong to DawaCheck or to the check on screen. "What is X?" about anything else is a medicine question.
_CHECK_WORDS = {
    "expiry", "expire", "expires", "expired", "exp", "batch", "alert", "alerts", "colour", "color", "red", "amber",
    "grey", "gray", "prescription", "pack", "packs", "result", "strength", "registration", "barcode", "status",
    "this", "it", "that", "these", "my", "the", "a", "an", "is", "iski", "iska", "iske", "ye", "yeh", "is",
    "nuskha", "nuskhe", "dabba", "dabbe", "natija", "rang", "match", "mehfooz",
}
_APP_WORDS = {"dawacheck", "dawa", "check", "drap", "app", "you", "your", "dawacheckrx", "rx",
              # everyday subjects that are not medicines ("what is your name", "aap ka naam kya hai", "kya haal hai")
              "name", "time", "day", "date", "weather", "joke", "purpose", "meaning", "up", "new", "wrong",
              "happening", "language", "aap", "ap", "ka", "ki", "ke", "naam", "nam", "mera", "meri", "tumhara",
              "haal", "hal", "scene", "masla", "kaam"}
_CHECK_RE = re.compile("|".join([
    r"\bexpir", r"\bexp\b", r"\bbatch", r"\balert", r"\bdrap\b", r"\bcolou?r\b", r"\b(red|amber|gr[ae]y)\b",
    r"\bprescri", r"\bmatch", r"\bpacks?\b", r"\bstrength\b", r"\bresult\b", r"\bbarcode\b",
    r"\b(iski|iska|iske|is ki|is ka|uski|uska)\b", r"\bnuskh", r"\bdabb", r"\bnatij", r"\brang\b", r"\bmiyaad\b",
    "میعاد", "ایکسپائر", "بیچ", "الرٹ", "ڈریپ", "نسخ", "رنگ", "ڈبہ", "ڈبے", "اس کی", "اس کا", "نتیجہ", "مل رہی", "ملتی",
]), re.IGNORECASE)
_APP_RE = re.compile("|".join([
    r"\bdawa ?ch?e?c?k", r"\bdawacheck", r"\bwhat can (you|it|this app) do\b", r"\bhow (do i|to|can i) use\b",
    r"\bwho (are|made) you\b", r"\bwhat are you\b", r"\bhelp\b", r"\bmadad\b", r"\bkya kar (sakt|skt)", r"\bkaise use\b",
    r"\bkaise (chalaun|chalate|istemal)", r"\bapp\b", r"\bwhat is drap\b", r"\bdrap kya\b",
    "ڈوا چیک", "دوا چیک", "کیا کر سکت", "کیسے استعمال", "مدد", "ایپ",
]), re.IGNORECASE)
_DRUG_INFO = re.compile("|".join([
    r"\bused? (for|to treat)\b", r"\buses? of\b", r"\bwhat (does|do) \w+ (do|treat)\b", r"\bwhat is \w+ for\b",
    r"\bhow (much|often|many) (\w+ )?(should|do|can|to|times?|tablets?|pills?|doses?|spoons?)\b",
    r"\bside[- ]?effects?\b", r"\b(mix|combine|together with|along with|interact)",
    r"\bsa+th\b.*\b(le|kha|mila|lena|khana)\b", r"\b(le|kha) (sakta|sakti|sakte|skta|skti)\b",
    r"\bwith (alcohol|food|milk)\b", r"\b(painkiller|antibiotic|tablet|medicine|dawa|dawai) for\b",
    r"\bkis (cheez|chiz|bimari|kaam|liye|lie)\b", r"\bkis ki dawa\b", r"\bkitni (dafa|bar|baar|khani|leni|goli)",
    r"\bdin (mein|me) kitn", r"\bsa(a)?th (le|kha|mila)", r"\bmila (ke|kar)\b",
    "کس لیے", "کس کام", "کس بیماری", "کتنی بار", "کتنی دفعہ", "دن میں کتنی", "سائیڈ ایفیکٹ", "ساتھ لے سکت",
    "ساتھ کھا سکت", "ملا کر",
]), re.IGNORECASE)
_GREETING = re.compile(r"\b(salaam?|assalam|aoa|hello|hi|hey|shukriya|thanks|thank you|khuda hafiz|allah hafiz|bye|"
                       r"good (morning|evening))\b|السلام|سلام|شکریہ|خدا حافظ|اللہ حافظ", re.IGNORECASE)
_NOT_TYPOS = {"that", "chat", "wheat", "whats", "watch", "match", "patch", "latch", "alter", "alerts", "batches"}
_VOCAB = ["what", "dawacheck", "expiry", "batch", "prescription", "alert", "help", "limits", "limitations"]
# Questions about the assistant itself. They go to the app card even with a check open, unless they name
# something concrete in the check (expiry, batch, alert, DRAP, colour, prescription, "iski", a pack name).
_SELF_RE = re.compile("|".join([
    r"\b(what|wat) (can|can'?t|cannot|could|do|don'?t|will|won'?t) (you|u)\b", r"\b(you|u) (can'?t|cannot|can not) do\b",
    r"\b(your|ur) (limits?|limitations?|job|purpose|features?|abilities)\b", r"\b(limits?|limitations?)\b",
    r"\b(who|what) are (you|u)\b", r"\bhow (do|can|should) (i|we) use\b", r"\bhow to use\b",
    r"\bhow does (this|it|dawacheck|the app|this app) work\b", r"^\s*help\b", r"\bhelp me\b", r"\bhelp\s*[?!.]*\s*$",
    r"\b(aap|ap|tum|tu) (kya|kia) (nahi?n? |nhi |na )?(kar|kr) (sakt|skt)", r"\b(aap|ap|tum) (kaun|kon) (ho|hain|hai)\b",
    r"\bkaise (use|istemal|istemaal|chala)", r"\bmadad\b",
    "آپ کیا کر سکت", "آپ کیا نہیں کر سکت", "آپ کون ہیں", "کیسے استعمال", "مدد",
]), re.IGNORECASE)
_WHAT_IS = re.compile(r"\b(?:what\s+is|what's|whats|wat\s+is)\s+(.+?)[?.!]*$", re.IGNORECASE)
_KYA_HAI = re.compile(r"^(.+?)\s+(?:kya|kia)\s+(?:hai|he|h|hain)\b", re.IGNORECASE)
_KYA_HAI_UR = re.compile(r"^(.+?)\s+کیا\s+(?:ہے|ہیں)")
_UR_ALLOWED = ("ڈوا چیک", "دوا چیک", "میعاد", "ایکسپائری", "بیچ", "الرٹ", "ڈریپ", "نسخ", "رنگ", "یہ", "اس ", "ڈبہ",
               "ڈبے", "نتیجہ", "ایپ", "آپ")


def fix_typos(message: str) -> str:
    """'Waht is DawaChek' -> 'what is dawacheck': close misspellings of a few app words (4+ letters only)."""
    def one(m):
        w = m.group(0)
        if len(w) < 4 or w.lower() in _NOT_TYPOS:
            return w
        hit = difflib.get_close_matches(w.lower(), _VOCAB, n=1, cutoff=0.75)
        return hit[0] if hit else w
    return re.sub(r"[A-Za-z]+", one, message or "")


def _subject_is_medicine(subject: str) -> bool:
    words = [w for w in re.findall(r"[a-z]+", subject.lower()) if w not in ("the", "a", "an", "this", "my", "your")]
    if not words:
        return False
    if any(w in _APP_WORDS or w in _CHECK_WORDS for w in words):
        return False
    return not _CHECK_RE.search(subject) and not _APP_RE.search(subject)


def is_drug_info(message: str) -> bool:
    """General medicine information ("what is X", "what is it used for", "how often", side effects, mixing)."""
    text = fix_typos(message).strip()
    if _DRUG_INFO.search(text):
        return True
    for pattern in (_WHAT_IS, _KYA_HAI):
        m = pattern.search(text)
        if m and _subject_is_medicine(m.group(1)):
            return True
    m = _KYA_HAI_UR.search(text)
    return bool(m and not any(w in m.group(1) for w in _UR_ALLOWED))


def _names_check(text: str, pack_names) -> bool:
    """A concrete check word, or the name of a pack in the open check."""
    low = text.lower()
    return bool(_CHECK_RE.search(text)) or any(n and len(n) >= 3 and n.lower() in low for n in pack_names)


def route(message: str, has_check: bool, pack_names=()) -> str:
    """Order: emergency, health, drug_info, (photo: the caller), app-about-itself, check, smalltalk.
    pack_names: brand/generic names in the open check, so "what is Panadol's expiry" stays a check question."""
    text = fix_typos(message)
    if _EMERGENCY.search(text):
        return "emergency"
    if is_health_question(text):
        return "health"
    if is_drug_info(text):
        return "drug_info"
    if _SELF_RE.search(text) and not _names_check(text, pack_names):
        return "app"
    if _APP_RE.search(text) and not (has_check and _CHECK_RE.search(text)):
        return "app"
    if _CHECK_RE.search(text):
        return "check"
    if _GREETING.search(text):
        return "smalltalk"
    return "check" if has_check else "smalltalk"


def app_card() -> str:
    return (PROMPTS_DIR / "app_card.txt").read_text(encoding="utf-8")


# ---------------------------------------------------------------- short-term memory (Python-built)

_TOPICS = (("expiry", re.compile(r"expir|\bexp\b|miyaad|میعاد|ایکسپائر", re.I)),
           ("batch / DRAP alert", re.compile(r"batch|alert|drap|بیچ|الرٹ|ڈریپ", re.I)),
           ("prescription match", re.compile(r"prescri|match|nuskh|نسخ", re.I)),
           ("result colour", re.compile(r"colou?r|\b(red|amber|gr[ae]y)\b|rang|رنگ", re.I)),
           ("about the app", _APP_RE))


def memory_summary(history: list[dict], ctx: dict | None) -> str:
    """One or two lines for Gemini: the last pack talked about and the last topic, found by Python in the last
    messages (newest first). Used so a follow-up like "iski expiry?" stays on the same pack."""
    pack, topic = None, None
    packs = (ctx or {}).get("packs", [])
    for msg in reversed(history):
        text = msg.get("text", "")
        if pack is None:
            for p in packs:
                names = [n for n in (p["name"], p["generic"]) if n != UNREADABLE]
                if (re.search(rf"\b(pack|ڈبہ)\s*{p['pack']}\b", text, re.I)
                        or any(n.lower() in text.lower() for n in names)):
                    pack = f"Pack {p['pack']} ({p['name']})"
                    break
        if topic is None and msg.get("role") == "user":
            topic = next((name for name, rx in _TOPICS if rx.search(text)), None)
        if pack and topic:
            break
    if pack is None and len(packs) == 1:
        pack = f"Pack 1 ({packs[0]['name']}), the only pack in this check"
    parts = [f"Last pack discussed: {pack}." if pack else "", f"Last topic: {topic}." if topic else ""]
    return " ".join(x for x in parts if x) or "Nothing discussed yet."


# ---------------------------------------------------------------- context (what Gemini may use)

UNREADABLE = "unreadable"


def _v(value):
    return value if value not in (None, "") else UNREADABLE


def build_context(check: Check) -> dict:
    """A compact view of what Python decided for this check. Only RED/AMBER/GREY colours. Missing values are
    "unreadable", never filled in. No patient name (never extracted), no doses or schedule."""
    compare = check.compare_json or {}
    line_status_by_pack = {r["pack_id"]: r["status"] for r in compare.get("results", []) if r.get("pack_id")}
    pack_no = {p.id: i for i, p in enumerate(check.packs, 1)}
    packs = []
    for p in check.packs:
        colour, reasons = pack_status(p.alert_status, p.expiry_status, line_status_by_pack.get(p.id))
        alert = p.alert if p.alert_status in ("ALERT_MATCH", "POSSIBLE_MATCH") else None
        packs.append({
            "pack": pack_no[p.id],
            "name": _v(p.brand_name or p.generic_name),
            "generic": _v(p.generic_name),
            "strength": _v(p.strength),
            "colour": colour,
            "reasons": reasons,
            "batch": _v(p.batch_no),
            "drap_alert_status": p.alert_status,
            "drap_alert": ({"alert_no": alert.alert_no, "classification": alert.classification,
                            "reason": alert.reason} if alert else None),
            "drap_note": "no alert found in our verified list" if p.alert_status == "NO_ALERT_FOUND" else None,
            "expiry_status": p.expiry_status,
            "expiry_date": p.exp_date.isoformat() if p.exp_date else UNREADABLE,
            "expiry_printed": _v(p.exp_raw),
        })
    lines = []
    line_by_id = {ln.id: ln for ln in check.lines}
    for r in compare.get("results", []):
        ln = line_by_id.get(r["line_id"])
        if ln is None:
            continue
        lines.append({
            "line": ln.line_no,
            "medicine": _v(ln.drug_text),
            "strength": _v(ln.strength),
            "status": r["status"],
            "reason": r.get("reason"),
            "pack": pack_no.get(r.get("pack_id")),
        })
    extra = [pack_no[e["pack_id"]] for e in compare.get("extra_packs", []) if e.get("pack_id") in pack_no]
    return {
        "overall": check.overall if check.overall in ("RED", "AMBER", "GREY") else None,
        "prescription_compared": bool(compare),
        "packs": packs,
        "prescription_lines": lines,
        "packs_not_on_prescription": extra,
    }


# ---------------------------------------------------------------- fixed Python summary (fallback + photo reply)

_OVERALL = {
    "RED": ("Overall: RED. A problem was found. Contact a pharmacist before using this medicine.",
            "مجموعی نتیجہ: سرخ۔ مسئلہ ملا ہے۔ دوا استعمال کرنے سے پہلے فارماسسٹ سے رابطہ کریں۔"),
    "AMBER": ("Overall: AMBER. Some things need checking. Ask your pharmacist.",
              "مجموعی نتیجہ: پیلا (امبر)۔ کچھ چیزوں کی جانچ ضروری ہے۔ فارماسسٹ سے پوچھیں۔"),
    "GREY": ("Overall: GREY. No problems found in what we could read. Confirm with your pharmacist.",
             "مجموعی نتیجہ: سرمئی۔ جو ہم پڑھ سکے اس میں کوئی مسئلہ نہیں ملا۔ اپنے فارماسسٹ سے تصدیق کریں۔"),
}
_COLOUR_UR = {"RED": "سرخ", "AMBER": "پیلا (امبر)", "GREY": "سرمئی"}
_LINE_STATUS = {
    "MATCH": ("matches the pack", "ڈبے سے ملتی ہے"),
    "MATCHES_READING": ("matches what we read on the prescription", "نسخے کی تحریر سے ملتی ہے"),
    "BRAND_NOT_READ": ("the brand could not be read", "برانڈ پڑھا نہیں جا سکا"),
    "SAME_GENERIC_DIFFERENT_BRAND": ("same generic, different brand", "وہی دوا، مختلف برانڈ"),
    "STRENGTH_DIFFERS": ("the strength is different from the pack", "طاقت ڈبے سے مختلف ہے"),
    "CHECK_WITH_PHARMACIST": ("check with your pharmacist", "فارماسسٹ سے چیک کروائیں"),
    "NOT_FOUND_IN_PACKS": ("not found in the packs", "ڈبوں میں نہیں ملی"),
}


def _alert_text(p: dict, ur: bool) -> str:
    s, b = p["drap_alert_status"], p["batch"]
    no = (p["drap_alert"] or {}).get("alert_no", "")
    if s == "ALERT_MATCH":
        return (f"بیچ {b} ڈریپ الرٹ {no} میں شامل ہے۔ استعمال سے پہلے فارماسسٹ سے رابطہ کریں۔" if ur
                else f"Batch {b} is listed in DRAP alert {no}. Contact a pharmacist before use.")
    if s == "POSSIBLE_MATCH":
        return (f"بیچ {b} ڈریپ الرٹ {no} کے ایک بیچ سے ملتا جلتا ہے۔ بیچ نمبر دوبارہ دیکھیں۔" if ur
                else f"Batch {b} is close to one in DRAP alert {no}. Recheck the batch number.")
    if s == "NO_ALERT_FOUND":
        return (f"بیچ {b}: ہماری تصدیق شدہ فہرست میں کوئی الرٹ نہیں ملا۔" if ur
                else f"Batch {b}: no alert found in our verified list.")
    return "بیچ نمبر پڑھا نہیں جا سکا۔" if ur else "The batch number could not be read."


def _expiry_text(p: dict, ur: bool) -> str:
    s, d = p["expiry_status"], p["expiry_date"]
    if s == "EXPIRED":
        return f"میعاد {d} کو ختم ہو چکی ہے۔" if ur else f"Expired on {d}."
    if s == "EXPIRES_SOON":
        return f"میعاد {d} کو ختم ہو رہی ہے (۹۰ دن کے اندر)۔" if ur else f"Expires on {d}, within 90 days."
    if s == "OK":
        return f"میعاد: {d}۔" if ur else f"Expiry: {d}."
    return "ایکسپائری کی تاریخ پڑھی نہیں جا سکی۔" if ur else "The expiry date could not be read."


def python_summary(ctx: dict, lang: str) -> str:
    ur = lang == "ur"
    out = []
    if ctx["overall"]:
        out.append(_OVERALL[ctx["overall"]][1 if ur else 0])
    if not ctx["packs"]:
        out.append(NO_PACKS[1 if ur else 0])
    for p in ctx["packs"]:
        label = p["name"] if p["strength"] == UNREADABLE else f"{p['name']} {p['strength']}"
        if ur:
            grey = " جو ہم پڑھ سکے اس میں کوئی مسئلہ نہیں ملا۔" if p["colour"] == "GREY" else ""
            out.append(f"ڈبہ {p['pack']} ({label}): {_COLOUR_UR[p['colour']]}۔{grey} {_alert_text(p, True)} {_expiry_text(p, True)}")
        else:
            grey = " No problem found in what we could read." if p["colour"] == "GREY" else ""
            out.append(f"Pack {p['pack']} ({label}): {p['colour']}.{grey} {_alert_text(p, False)} {_expiry_text(p, False)}")
    for ln in ctx["prescription_lines"]:
        en, urt = _LINE_STATUS.get(ln["status"], ("check with your pharmacist", "فارماسسٹ سے چیک کروائیں"))
        out.append(f"نسخے کی سطر {ln['line']} ({ln['medicine']}): {urt}۔" if ur
                   else f"Prescription line {ln['line']} ({ln['medicine']}): {en}.")
    if ctx["packs"] and not ctx["prescription_compared"]:
        out.append("اس چیک میں نسخے سے موازنہ نہیں ہوا۔" if ur else "This check was not compared with a prescription.")
    return "\n".join(out)


def health_reply() -> str:
    """The fixed reply for health and medicine-information questions, in English and Urdu."""
    return f"{HEALTH_EN}\n{HEALTH_UR}"


def emergency_reply() -> str:
    return f"{EMERGENCY_EN}\n{EMERGENCY_UR}\n\n{HEALTH_EN}\n{HEALTH_UR}"


# ---------------------------------------------------------------- validating Gemini's reply

_URDU_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_SAFE_WORDS = re.compile(r"safe|محفوظ|meh?fooz|mahfooz|mehfuz|bilkul theek|بالکل ٹھیک|good for (your|my) health|"
                         r"sehat ke li?ye ach|صحت کے لیے اچھ", re.IGNORECASE)
# Medicine or health information, never allowed in app / small-talk answers.
_MED_INFO = re.compile("|".join([
    r"\bused? (for|to treat)\b", r"\b(relieves?|reduces?|lowers?|helps? with)\b", r"\b(fever|pain|headache|infection|"
    r"blood pressure|diabetes|cough|cold|flu)\b", r"\bpainkiller\b", r"\bantibiotic\b", r"\bparacetamol\b",
    "بخار", "درد", "انفیکشن", "بلڈ پریشر", "شوگر",
]), re.IGNORECASE)
# "I can't give doses, a diagnosis or treatment advice": the app describing its limits, allowed in app / smalltalk.
_NEGATED = re.compile(
    r"\b(no|not|never|can'?t|cannot|don'?t|doesn'?t|won'?t|nahi|nahin)\b(?:[\s,]+(?:\w+|or|and)){0,6}?[\s,]+"
    r"(?:dos(?:e|es|age|ing)|diagnos\w*|treatment|side[- ]?effects?|medical advice|health advice)"
    r"(?:(?:\s*,\s*|\s+(?:or|and)\s+)(?:an?\s+)?(?:dos(?:e|es|age|ing)|diagnos\w*|treatment|side[- ]?effects?))*\b"
    r"|(?:خوراک|تشخیص|علاج)[^۔]{0,30}نہیں",
    re.IGNORECASE,
)
_ADVICE = re.compile("|".join([
    r"\bdos(e|es|age|ing)\b", r"\b(you|u) (can|should|may|must) (take|use|eat|stop|continue|have|give)\b",
    r"\btake (it|this|them|one|two|\d)\b", r"\b(times|tablets?|pills?) (a|per) day\b", r"\bdiagnos",
    r"\byou (may|might) have\b", r"\b(treat|treats|treatment|cure|cures|healthy|harmless)\b",
    r"\bside[- ]?effects?\b", r"\bfine to (take|use)\b", r"\bgood for\b", r"\bokay to (take|use)\b",
    "خوراک", "تشخیص", "علاج", "استعمال کر سکتے", "استعمال کر سکتی", "کھا سکتے", "کھا سکتی", "کھا سکتا",
    "فائدہ",
]), re.IGNORECASE)
_TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9./\-]*")
_DIGITS = re.compile(r"\d+")
_MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
     "november", "december"], 1)}
_MONTH_ABBR = {m[:3]: i for m, i in _MONTHS.items()}
_MONTHS_UR = {"جنوری": 1, "فروری": 2, "مارچ": 3, "اپریل": 4, "مئی": 5, "جون": 6, "جولائی": 7, "اگست": 8,
              "ستمبر": 9, "اکتوبر": 10, "نومبر": 11, "دسمبر": 12}


def _norm(tok: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", tok.upper())


def _months_in(text: str) -> set[int]:
    found = set()
    for w in re.findall(r"[a-z]+", text.lower()):
        if w == "may":
            continue  # "may" is far more often the verb than the month
        if w in _MONTHS:
            found.add(_MONTHS[w])
        elif w in _MONTH_ABBR or w == "sept":
            found.add(_MONTH_ABBR.get(w, 9))
    for w, i in _MONTHS_UR.items():
        if w in text:
            found.add(i)
    return found


def _allowed(ctx: dict, question: str, extra: str = "") -> tuple[set[str], set[str], set[int]]:
    """Digit runs, letter+digit tokens and months that a reply may mention: only those in the check data, the
    user's own question, or `extra` (the app card and the earlier chat messages)."""
    blob = " ".join([json.dumps(ctx, ensure_ascii=False), question or "", extra]).translate(_URDU_DIGITS)
    digits = set(_DIGITS.findall(blob))
    tokens = {_norm(t) for t in _TOKEN.findall(blob)}
    months = _months_in(blob)
    for d in re.findall(r"\d{4}-(\d{2})-\d{2}", blob):  # an ISO expiry date allows its month name
        months.add(int(d))
    for m in re.findall(r"\b(\d{1,2})\s*[/\-.]\s*\d{2,4}\b", blob):  # "EXP 03/2027" allows March
        if 1 <= int(m) <= 12:
            months.add(int(m))
    return digits, tokens, months


def validate(reply: str, ctx: dict, question: str, extra: str = "", mode: str = "check") -> str | None:
    """None when the reply may be shown, else the reason it was rejected (for the log and the one retry).
    mode "app" / "smalltalk": no medicine or health information at all."""
    text = (reply or "").strip()
    if not text:
        return "empty"
    if len(text) > 1200:
        return "too long"
    if _SAFE_WORDS.search(text):
        return "says safe"
    advice_text = _NEGATED.sub(" ", text) if mode != "check" else text  # "I can't give doses" describes a limit
    if _ADVICE.search(advice_text):
        return "dose or diagnosis advice"
    if mode != "check" and _MED_INFO.search(advice_text):
        return "medicine information"
    plain = text.translate(_URDU_DIGITS)
    digits, tokens, months = _allowed(ctx, question, extra)
    for run in _DIGITS.findall(plain):
        if run not in digits:
            return f"number {run} not in the check"
    for tok in _TOKEN.findall(plain):
        n = _norm(tok)
        if any(c.isdigit() for c in n) and any(c.isalpha() for c in n) and n not in tokens:
            if not any(n in t for t in tokens):  # "20MG" inside "OMEGA20MG" is fine; an invented batch is not
                return f"token {tok} not in the check"
    if _months_in(plain) - months:
        return "month not in the check"
    return None


def detect_lang(message: str, lang: str | None) -> str:
    if lang in ("en", "ur"):
        return lang
    return "ur" if re.search(r"[؀-ۿ]", message or "") else "en"


def today() -> date:
    return date.today()
