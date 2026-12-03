"""schedule_ur.py (SPEC 8.9). Fixed table, no AI."""
import pytest

from app.services.schedule_ur import UNKNOWN, duration, frequency, line_schedule, summaries


def test_pattern_1_0_1():
    assert frequency("1+0+1") == ("صبح ایک، رات ایک", "Morning: 1, Night: 1")


def test_code_bd():
    assert frequency("BD") == ("دن میں دو بار", "Two times a day")
    assert frequency(" b.d. ") == frequency("BD")


@pytest.mark.parametrize("raw, en", [
    ("1-1-1", "Morning: 1, Noon: 1, Night: 1"),
    ("½+0+½", "Morning: ½, Night: ½"),
    ("1/2 + 0 + 1/2", "Morning: ½, Night: ½"),
    ("0+0+2", "Night: 2"),
    ("HS", "At bedtime"),
    ("prn", "When needed"),
])
def test_frequencies(raw, en):
    assert frequency(raw)[1] == en


@pytest.mark.parametrize("raw", ["", None, "0+0+0", "1+4+1", "1+1", "twice", "دن میں دو بار"])
def test_unknown_asks_pharmacist(raw):
    assert frequency(raw) == UNKNOWN


def test_half_in_urdu():
    assert frequency("½+0+0")[0] == "صبح آدھی"


def test_duration():
    assert duration("5 days") == ("۵ دن تک", "for 5 days")
    assert duration("1 Week") == ("۱ ہفتے تک", "for 1 week")
    assert duration("2 months") == ("۲ مہینے تک", "for 2 months")
    assert duration("till better") is None and duration(None) is None


def test_line_schedule_with_duration_and_warnings():
    ur, en = line_schedule("1+0+1", "5 days")
    assert (ur, en) == ("صبح ایک، رات ایک، ۵ دن تک", "Morning: 1, Night: 1, for 5 days")
    ur, en = line_schedule("BD", None, strength_differs=True, alert_no="59", expired=True)
    assert en.split("\n") == [
        "Two times a day",
        "Strength differs from the prescription. Confirm with your pharmacist.",
        "This batch is in DRAP alert 59. Contact a pharmacist before use.",
        "This medicine has expired.",
    ]
    assert ur.count("\n") == 3 and "59" in ur


def test_summaries():
    ur, en = summaries("GREY", [("Augmentin", "صبح ایک", "Morning: 1")])
    assert en == "No problems found in what we could read. Confirm with your pharmacist.\nAugmentin: Morning: 1"
    assert ur.endswith("Augmentin: صبح ایک")


def test_never_says_safe():
    for overall in ("RED", "AMBER", "GREY"):
        assert "safe" not in summaries(overall, [])[1].lower()


# ---- B1: extra cases, expected values from SPEC 8.9 ----

@pytest.mark.parametrize("raw, expected", [
    ("QID", ('دن میں چار بار', 'Four times a day')),
    ("SOS", ('ضرورت کے وقت', 'When needed')),
    ("TDS", ('دن میں تین بار', 'Three times a day')),
    ("½+0+½", ('صبح آدھی، رات آدھی', "Morning: ½, Night: ½")),
    ("1-1-1", ('صبح ایک، دوپہر ایک، رات ایک', "Morning: 1, Noon: 1, Night: 1")),
])
def test_b1_frequency_urdu_and_english(raw, expected):
    assert frequency(raw) == expected


@pytest.mark.parametrize("dur, expected", [
    ("1 week", ('۱ ہفتے تک', "for 1 week")),
    ("2 months", ('۲ مہینے تک', "for 2 months")),
])
def test_b1_duration_with_fixed_frequency(dur, expected):
    base_ur, base_en = frequency("1+0+1")
    ur, en = line_schedule("1+0+1", dur)
    assert ur == base_ur + "، " + expected[0]
    assert en == base_en + ", " + expected[1]
