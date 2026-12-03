"""Expiry parsing and status (SPEC 8.3). Pure: `today` is always passed in."""
import calendar
import re
from datetime import date

SOON_DAYS = 90
_MONTHS = {m.upper(): i for i, m in enumerate(calendar.month_abbr) if m}
_PREFIX = re.compile(r"^(?:EXP\s*DATE|EXPIRY|EXP\.?|EXP)\s*:?\s*", re.IGNORECASE)


def _end_of_month(year: int, month: int) -> date | None:
    if not 1 <= month <= 12:
        return None
    return date(year, month, calendar.monthrange(year, month)[1])


def parse_expiry(raw: str | None) -> date | None:
    if not raw or not raw.strip():
        return None
    s = _PREFIX.sub("", raw.strip()).strip().upper()
    try:
        if m := re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s):          # DD/MM/YYYY
            return date(int(m[3]), int(m[2]), int(m[1]))
        if m := re.fullmatch(r"(\d{1,2})\s*[/.-]\s*(\d{4})", s):            # MM/YYYY, MM-YYYY, MM.YYYY
            return _end_of_month(int(m[2]), int(m[1]))
        if m := re.fullmatch(r"(\d{1,2})-(\d{2})", s):                     # MM-YY
            return _end_of_month(2000 + int(m[2]), int(m[1]))
        if m := re.fullmatch(r"([A-Z]{3})\s+(\d{4})", s):                  # MON YYYY
            return _end_of_month(int(m[2]), _MONTHS[m[1]]) if m[1] in _MONTHS else None
        if m := re.fullmatch(r"([A-Z]{3})-(\d{2})", s):                    # MON-YY
            return _end_of_month(2000 + int(m[2]), _MONTHS[m[1]]) if m[1] in _MONTHS else None
        if m := re.fullmatch(r"(\d{4})-(\d{1,2})", s):                     # YYYY-MM
            return _end_of_month(int(m[1]), int(m[2]))
    except ValueError:
        return None
    return None


def expiry_status(exp_date: date | None, today: date) -> str:
    if exp_date is None:
        return "UNKNOWN"
    if exp_date < today:
        return "EXPIRED"
    if (exp_date - today).days <= SOON_DAYS:
        return "EXPIRES_SOON"
    return "OK"
