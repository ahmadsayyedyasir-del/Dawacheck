"""Expiry parsing and status (SPEC 8.3). Pure: `today` is always passed in. The AI never compares dates.

Only unambiguous formats are accepted. Anything else is UNKNOWN: we never guess an unclear date.
  DD/MM/YYYY  DD-MM-YY  YYYY-MM-DD                     -> that exact day
  MM/YYYY  MM-YY  MM.YY  MON YYYY  MON-YY  MARCH 2027  YYYY-MM   -> last day of that month
Separators / - . and spaces all work. Prefixes like "EXP", "Exp. Date:", "Expiry", "Use by" are ignored.
"27/03" (could be YY/MM) and "3/4/27" with an impossible month are rejected, not guessed."""
import calendar
import re
from dataclasses import dataclass
from datetime import date

SOON_DAYS = 90
MIN_YEAR, MAX_YEAR = 2000, 2099

_MONTHS: dict[str, int] = {}
for _i in range(1, 13):
    _MONTHS[calendar.month_abbr[_i].upper()] = _i
    _MONTHS[calendar.month_name[_i].upper()] = _i
_MONTHS["SEPT"] = 9

_PREFIX = re.compile(
    r"^(?:EXP(?:IRY|IRES|\.)?\s*(?:DATE|DT\.?|ON)?|USE\s+(?:BY|BEFORE)|E\.?)\s*[:.\-]?\s*",
    re.IGNORECASE,
)
_SEP = r"\s*[/.\-]\s*|\s+"


@dataclass(frozen=True)
class Parsed:
    day: date
    month_only: bool  # True when the pack printed only month + year


def _year(y: str) -> int | None:
    n = int(y) + (2000 if len(y) == 2 else 0)
    return n if MIN_YEAR <= n <= MAX_YEAR else None


def _end_of_month(year: int | None, month: int) -> Parsed | None:
    if year is None or not 1 <= month <= 12:
        return None
    return Parsed(date(year, month, calendar.monthrange(year, month)[1]), True)


def _day(year: int | None, month: int, day: int) -> Parsed | None:
    if year is None:
        return None
    try:
        return Parsed(date(year, month, day), False)
    except ValueError:
        return None


def parse_expiry_detail(raw: str | None) -> Parsed | None:
    if not raw or not raw.strip():
        return None
    s = _PREFIX.sub("", raw.strip(), count=1).strip().rstrip(".").strip().upper()
    s = s.replace("’", "'")
    sep = _SEP
    if m := re.fullmatch(rf"(\d{{4}})(?:{sep})(\d{{1,2}})(?:{sep})(\d{{1,2}})", s):  # YYYY-MM-DD
        return _day(_year(m[1]), int(m[2]), int(m[3]))
    if m := re.fullmatch(rf"(\d{{1,2}})(?:{sep})(\d{{1,2}})(?:{sep})(\d{{4}}|\d{{2}})", s):  # DD/MM/YYYY, DD/MM/YY
        return _day(_year(m[3]), int(m[2]), int(m[1]))
    if m := re.fullmatch(rf"(\d{{1,2}})(?:{sep})(\d{{4}})", s):  # MM/YYYY
        return _end_of_month(_year(m[2]), int(m[1]))
    if m := re.fullmatch(rf"(\d{{4}})(?:{sep})(\d{{1,2}})", s):  # YYYY-MM
        return _end_of_month(_year(m[1]), int(m[2]))
    if m := re.fullmatch(rf"(\d{{1,2}})(?:{sep})(\d{{2}})", s):  # MM/YY (team decision); 27/03 -> month 27 -> None
        return _end_of_month(_year(m[2]), int(m[1]))
    if m := re.fullmatch(r"([A-Z]{3,9})\.?(?:\s*[/.\-']\s*|\s+)?'?(\d{4}|\d{2})", s):  # MAR 2027, MAR-27, MARCH'27
        month = _MONTHS.get(m[1])
        return _end_of_month(_year(m[2]), month) if month else None
    if m := re.fullmatch(r"(\d{1,2})(?:\s*[/.\-]\s*|\s+)([A-Z]{3,9})\.?(?:\s*[/.\-]\s*|\s+)(\d{4}|\d{2})", s):  # 31 MAR 2027
        month = _MONTHS.get(m[2])
        return _day(_year(m[3]), month, int(m[1])) if month else None
    return None


def parse_expiry(raw: str | None) -> date | None:
    p = parse_expiry_detail(raw)
    return p.day if p else None


def expiry_status(exp_date: date | None, today: date) -> str:
    if exp_date is None:
        return "UNKNOWN"
    if exp_date < today:
        return "EXPIRED"
    if (exp_date - today).days <= SOON_DAYS:
        return "EXPIRES_SOON"
    return "OK"


@dataclass(frozen=True)
class ExpiryCheck:
    exp_date: date | None
    status: str   # EXPIRED | EXPIRES_SOON | OK | UNKNOWN
    note: str     # plain-English explanation, shown on the card


def check_expiry(exp_raw: str | None, mfg_raw: str | None, today: date) -> ExpiryCheck:
    """Parse, sanity-check against the manufacturing date, and explain. Never guesses an unclear date."""
    raw = (exp_raw or "").strip()
    if not raw:
        return ExpiryCheck(None, "UNKNOWN", "No expiry date could be read from the photo. Check the pack yourself.")
    p = parse_expiry_detail(raw)
    if p is None:
        return ExpiryCheck(None, "UNKNOWN",
                           f"The expiry text \"{raw}\" is not a date we can read safely, so we did not guess it.")
    mfg = parse_expiry_detail(mfg_raw)
    if mfg is not None and p.day <= mfg.day:
        return ExpiryCheck(None, "UNKNOWN",
                           f"The expiry \"{raw}\" is not after the manufacturing date \"{mfg_raw}\", "
                           "so the reading is probably wrong. Check the pack yourself.")
    status = expiry_status(p.day, today)
    when = f"{p.day.day} {calendar.month_abbr[p.day.month]} {p.day.year}"
    if p.month_only:
        when += " (end of the printed month)"
    days = (p.day - today).days
    if status == "EXPIRED":
        note = f"Expired on {when}, {-days} {'day' if days == -1 else 'days'} ago. Do not use it; ask your pharmacist."
    elif status == "EXPIRES_SOON":
        note = f"Expires on {when}, in {days} {'day' if days == 1 else 'days'}. Make sure you can finish it before then."
    else:
        note = f"Expires on {when}, {days} days from today. This checks the date only, not the medicine's quality."
    return ExpiryCheck(p.day, status, note)
