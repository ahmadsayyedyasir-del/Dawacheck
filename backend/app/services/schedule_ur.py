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

_CODES = {
    "OD": ("دن میں ایک بار", "Once a day"),
    "BD": ("دن میں دو بار", "Two times a day"),
    "TDS": ("دن میں تین بار", "Three times a day"),
    "QID": ("دن میں چار بار", "Four times a day"),
    "HS": ("رات سونے سے پہلے", "At bedtime"),
    "SOS": ("ضرورت کے وقت", "When needed"),
    "PRN": ("ضرورت کے وقت", "When needed"),
}
UNKNOWN = ("خوراک واضح نہیں، فارماسسٹ سے پوچھیں", "Dose unclear, ask your pharmacist")

_DURATION = re.compile(r"(\d+)\s*(day|days|week|weeks|month|months)", re.IGNORECASE)
_DURATION_UR = {"day": "دن", "week": "ہفتے", "month": "مہینے"}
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
    if len(parts) == 3:
        ur, en = [], []
        for value, (slot_ur, slot_en) in zip(parts, _SLOTS):
            if value in _ZERO:
                continue
            if value not in _VALUES:
                return UNKNOWN
            v_ur, v_en = _VALUES[value]
            ur.append(f"{slot_ur} {v_ur}")
            en.append(f"{slot_en}: {v_en}")
        return ("، ".join(ur), ", ".join(en)) if ur else UNKNOWN
    code = re.sub(r"[.\s]", "", s).upper()
    return _CODES.get(code, UNKNOWN)


def duration(raw: str | None) -> tuple[str, str] | None:
    """(urdu, english) for "N day(s) | week(s) | month(s)", or None if missing or unparseable."""
    m = _DURATION.fullmatch((raw or "").strip())
    if not m:
        return None
    n = int(m[1])
    unit = m[2].lower().rstrip("s")
    return f"{str(n).translate(_URDU_DIGITS)} {_DURATION_UR[unit]} تک", f"for {n} {unit}{'' if n == 1 else 's'}"


def line_schedule(frequency_raw: str | None, duration_raw: str | None, *, strength_differs: bool = False,
                  alert_no: str | None = None, expired: bool = False) -> tuple[str, str]:
    """(schedule_ur, schedule_en) for one Rx line, with warnings each on a new line.
    alert_no is set when the paired pack is ALERT_MATCH; expired when the paired pack is EXPIRED."""
    ur, en = frequency(frequency_raw)
    if d := duration(duration_raw):
        ur, en = f"{ur}، {d[0]}", f"{en}, {d[1]}"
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
    ur = [head_ur] + [f"{drug}: {s_ur}" for drug, s_ur, _ in lines]
    en = [head_en] + [f"{drug}: {s_en}" for drug, _, s_en in lines]
    return "\n".join(ur), "\n".join(en)
