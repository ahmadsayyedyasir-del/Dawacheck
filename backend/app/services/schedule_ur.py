"""Urdu + simple English schedule from a fixed table (SPEC 8.9). Pure: NO AI, no I/O.
Urdu strings are copied from SPEC 8.9; a teammate who writes Urdu proofreads them."""
import re

_VALUES = {
    "1": ("ایک", "1"),
    "2": ("دو", "2"),
    "3": ("تین", "3"),
    "½": ("آدھی", "½"),
    "1/2": ("آدھی", "½"),
    "0.5": ("آدھی", "½"),
}
_ZERO = {"0"}
_SLOTS = (("صبح", "Morning"), ("دوپہر", "Noon"), ("رات", "Night"))
_SLOTS4 = (("صبح", "Morning"), ("دوپہر", "Noon"), ("شام", "Evening"), ("رات", "Night"))  # a+b+c+d

_CODES = {
    "OD": ("دن میں ایک بار", "Once a day"),
    "BD": ("دن میں دو بار", "Two times a day"),
    "TDS": ("دن میں تین بار", "Three times a day"),
    "QID": ("دن میں چار بار", "Four times a day"),
    "HS": ("رات سونے سے پہلے", "At bedtime"),
    "SOS": ("ضرورت کے وقت", "When needed"),
    "PRN": ("ضرورت کے وقت", "When needed"),
}
# Same meaning, other common spellings (no new wording).
_ALIASES = {"QD": "OD", "BID": "BD", "TID": "TDS", "QDS": "QID", "QHS": "HS"}
UNKNOWN = ("خوراک واضح نہیں، فارماسسٹ سے پوچھیں", "Dose unclear, ask your pharmacist")

_DURATION = re.compile(
    r"(?:for\s+|x\s*|×\s*)?(\d+)\s*(days?|d|weeks?|wks?|w|months?|mo|mths?)\.?", re.IGNORECASE)
_DURATION_FRACTION = re.compile(r"(?:for\s+|x\s*|×\s*)?(\d+)\s*/\s*(7|52|12)")  # 5/7 = 5 days, 2/52 = 2 weeks
_UNIT = {"day": "day", "days": "day", "d": "day", "week": "week", "weeks": "week", "wk": "week", "wks": "week",
         "w": "week", "month": "month", "months": "month", "mo": "month", "mth": "month", "mths": "month"}
_FRACTION_UNIT = {"7": "day", "52": "week", "12": "month"}
_DURATION_UR = {"day": "دن", "week": "ہفتے", "month": "مہینے"}

# Instructions written on the prescription, mapped with a fixed table (never translated by AI).
_INSTRUCTIONS = [
    (re.compile(r"\bafter\s+(?:meals?|food|eating|breakfast|dinner|lunch)\b|\bp\.?\s?c\.?(?=[\s,]|$)", re.I),
     ("کھانے کے بعد", "After meals")),
    (re.compile(r"\bbefore\s+(?:meals?|food|eating|breakfast|dinner|lunch)\b|\ba\.?\s?c\.?(?=[\s,]|$)", re.I),
     ("کھانے سے پہلے", "Before meals")),
    (re.compile(r"\bwith\s+(?:meals?|food)\b", re.I), ("کھانے کے ساتھ", "With meals")),
    (re.compile(r"\bempty\s+stomach\b", re.I), ("خالی پیٹ", "On an empty stomach")),
]
_ARABIC = re.compile(r"[؀-ۿ]")
_URDU_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")

WARN_STRENGTH = ("طاقت نسخے سے مختلف ہے، فارماسسٹ سے تصدیق کریں",
                 "Strength differs from the prescription. Confirm with your pharmacist.")
WARN_ALERT = ("یہ بیچ ڈریپ الرٹ {alert_no} میں شامل ہے۔ استعمال سے پہلے فارماسسٹ سے رابطہ کریں",
              "This batch is in DRAP alert {alert_no}. Contact a pharmacist before use.")
WARN_EXPIRED = ("یہ دوا زائد المیعاد ہے", "This medicine has expired.")

OVERALL = {
    "RED": ("مسئلہ ملا ہے۔ دوا استعمال کرنے سے پہلے فارماسسٹ سے رابطہ کریں۔",
            "Problem found. Contact a pharmacist before using this medicine."),
    "AMBER": ("کچھ چیزوں کی جانچ ضروری ہے۔ فارماسسٹ سے پوچھیں۔",
              "Some things need checking. Ask your pharmacist."),
    "GREY": ("جو ہم پڑھ سکے اس میں کوئی مسئلہ نہیں ملا۔ اپنے فارماسسٹ سے تصدیق کریں۔",
             "No problems found in what we could read. Confirm with your pharmacist."),
}


def frequency(raw: str | None) -> tuple[str, str]:
    """(urdu, english) for a frequency such as 1+0+1, 1-0-1, ½+0+½, BD, b.d., HS. Unknown → ask the pharmacist."""
    s = (raw or "").strip()
    if not s:
        return UNKNOWN
    parts = re.split(r"\s*[+-]\s*", s)
    if len(parts) in (3, 4):
        ur, en = [], []
        for value, (slot_ur, slot_en) in zip(parts, _SLOTS if len(parts) == 3 else _SLOTS4):
            if value in _ZERO:
                continue
            if value not in _VALUES:
                return UNKNOWN
            v_ur, v_en = _VALUES[value]
            ur.append(f"{slot_ur} {v_ur}")
            en.append(f"{slot_en}: {v_en}")
        return ("، ".join(ur), ", ".join(en)) if ur else UNKNOWN
    code = re.sub(r"[.\s]", "", s).upper()
    return _CODES.get(_ALIASES.get(code, code), UNKNOWN)


def duration(raw: str | None) -> tuple[str, str] | None:
    """(urdu, english) for "N day(s) | week(s) | month(s)", or None if missing or unparseable."""
    text = (raw or "").strip()
    if m := _DURATION.fullmatch(text):
        n, unit = int(m[1]), _UNIT[m[2].lower()]
    elif m := _DURATION_FRACTION.fullmatch(text):
        n, unit = int(m[1]), _FRACTION_UNIT[m[2]]
    else:
        return None
    if n <= 0:
        return None
    return f"{str(n).translate(_URDU_DIGITS)} {_DURATION_UR[unit]} تک", f"for {n} {unit}{'' if n == 1 else 's'}"


def instructions(notes: str | None) -> tuple[str, str] | None:
    """(urdu, english) for the doctor's instructions, from a fixed table. Urdu written by the doctor is kept
    exactly as written. Anything else stays in English as written ("Note as written: ...") and is never
    translated or reworded. None when there are no notes."""
    text = (notes or "").strip()
    if not text:
        return None
    found = [pair for rx, pair in _INSTRUCTIONS if rx.search(text)]
    if found:
        ur, en = "، ".join(u for u, _ in found), ", ".join(e for _, e in found)
        rest = text
        for rx, _ in _INSTRUCTIONS:
            rest = rx.sub(" ", rest)
        if re.search(r"[A-Za-z؀-ۿ]", re.sub(r"\b(?:and|or|take|the)\b", " ", rest, flags=re.I)):
            en += f"\nNote as written: {text}"  # part of the note is not in the table: never drop it
        return ur, en
    if _ARABIC.search(text):
        return text, f"Doctor's note (in Urdu): {text}"
    return "", f"Note as written: {text}"


def line_schedule(frequency_raw: str | None, duration_raw: str | None, *, strength_differs: bool = False,
                  alert_no: str | None = None, expired: bool = False, notes: str | None = None) -> tuple[str, str]:
    """(schedule_ur, schedule_en) for one Rx line, with warnings each on a new line.
    alert_no is set when the paired pack is ALERT_MATCH; expired when the paired pack is EXPIRED."""
    ur, en = frequency(frequency_raw)
    if d := duration(duration_raw):
        ur, en = f"{ur}، {d[0]}", f"{en}, {d[1]}"
    if ins := instructions(notes):
        if ins[0]:
            ur = f"{ur}، {ins[0]}"
        en = f"{en}, {ins[1]}" if ins[0] else f"{en}\n{ins[1]}"
    warnings = []
    if strength_differs:
        warnings.append(WARN_STRENGTH)
    if alert_no:
        warnings.append((WARN_ALERT[0].format(alert_no=alert_no), WARN_ALERT[1].format(alert_no=alert_no)))
    if expired:
        warnings.append(WARN_EXPIRED)
    for w_ur, w_en in warnings:
        ur, en = f"{ur}\n{w_ur}", f"{en}\n{w_en}"
    return ur, en


def summaries(overall: str, lines: list[tuple[str, str, str]]) -> tuple[str, str]:
    """(urdu_summary, english_summary): the overall sentence, then "{drug_text}: {schedule}" per line.
    lines: (drug_text, schedule_ur, schedule_en) in line order."""
    head_ur, head_en = OVERALL[overall]
    # A name that could not be read stays empty in the data; here it is labelled, never filled in.
    ur_name = [d or f"دوا {str(n).translate(_URDU_DIGITS)} (نام پڑھا نہیں جا سکا)" for n, (d, _, _) in enumerate(lines, 1)]
    en_name = [d or f"Medicine {n} (name not readable)" for n, (d, _, _) in enumerate(lines, 1)]
    ur = [head_ur] + [f"{name}: {s_ur}" for name, (_, s_ur, _) in zip(ur_name, lines)]
    en = [head_en] + [f"{name}: {s_en}" for name, (_, _, s_en) in zip(en_name, lines)]
    return "\n".join(ur), "\n".join(en)
