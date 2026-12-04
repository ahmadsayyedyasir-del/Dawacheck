from datetime import date

import pytest

from app.services.expiry import expiry_status, parse_expiry

TODAY = date(2026, 12, 3)


@pytest.mark.parametrize("raw, expected", [
    ("EXP 03/2027", date(2027, 3, 31)),
    ("MAR-25", date(2025, 3, 31)),
    ("02-28", date(2028, 2, 29)),
    ("Exp. : jan 2027", date(2027, 1, 31)),
    ("EXPIRY 2027-06", date(2027, 6, 30)),
    ("EXP DATE: 15/04/2027", date(2027, 4, 15)),
    ("12-2027", date(2027, 12, 31)),
    ("EXP 12.2027", date(2027, 12, 31)),
    ("exp: 3-2027", date(2027, 3, 31)),
    ("13/2027", None),
    ("13-2027", None),
    ("31/02/2027", None),
    ("soon", None),
    ("", None),
    (None, None),
])
def test_parse_expiry(raw, expected):
    assert parse_expiry(raw) == expected


def test_statuses():
    assert expiry_status(parse_expiry("MAR-25"), TODAY) == "EXPIRED"
    assert expiry_status(parse_expiry(""), TODAY) == "UNKNOWN"
    assert expiry_status(parse_expiry("EXP 03/2027"), TODAY) == "OK"          # 118 days away
    assert expiry_status(date(2027, 3, 3), TODAY) == "EXPIRES_SOON"            # exactly 90 days
    assert expiry_status(date(2027, 3, 4), TODAY) == "OK"                      # 91 days
    assert expiry_status(TODAY, TODAY) == "EXPIRES_SOON"


# ---- B1: extra cases, expected values from SPEC 8.3 (today = 2026-12-03) ----

@pytest.mark.parametrize("raw", ["MAR 2027", "2027-03"])
def test_b1_month_end_and_status(raw):
    d = parse_expiry(raw)
    assert d == date(2027, 3, 31)
    assert expiry_status(d, TODAY) == "OK"  # 118 days away


@pytest.mark.xfail(reason="SPEC gap: MM/YY not parsed", strict=False)
def test_b1_mm_slash_yy():
    d = parse_expiry("03/27")  # packs print MM/YY (team decision)
    assert d == date(2027, 3, 31)
    assert expiry_status(d, TODAY) == "OK"
