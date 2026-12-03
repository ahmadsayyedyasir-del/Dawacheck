"""compare.py (SPEC 8.4-8.8). Pure functions, no network."""
import pytest

from app.services.compare import LineIn, PackIn, compare, name_norm, name_scores, overall_colour, strength_compare


def line(id=1, line_no=None, drug_text="Augmentin", strength="625mg", legibility="clear", edited=False):
    return LineIn(id, line_no or id, drug_text, strength, legibility, edited)


def pack(id=1, image_index=None, brand="Augmentin", generic="amoxicillin clavulanate", strength="625mg",
         alert="NO_ALERT_FOUND", expiry="OK"):
    return PackIn(id, id - 1 if image_index is None else image_index, brand, generic, strength, alert, expiry)


# ---- 8.4 strength ----

@pytest.mark.parametrize("a, b, expected", [
    ("0.5 g", "500mg", "SAME"),
    ("250mg", "500 mg", "DIFFERS"),
    ("500 MCG", "0.5mg", "SAME"),
    ("500/125mg", "500/125 mg", "SAME"),
    ("500/125mg", "875/125mg", "DIFFERS"),
    ("500/125mg", "625mg", "UNCLEAR"),   # combination vs single
    ("500", "500mg", "UNCLEAR"),         # bare number
    (None, "500mg", "UNCLEAR"),          # missing (decision 7)
    ("5ml", "5ml", "UNCLEAR"),           # not a mg unit
])
def test_strength(a, b, expected):
    assert strength_compare(a, b) == expected


# ---- 8.5 names ----

def test_name_norm():
    assert name_norm("Tab. Panadol 500 mg") == "panadol"
    assert name_norm("Syp. Calpol 120mg/5ml") == "calpol"
    assert name_norm(None) == ""


def test_name_scores_missing_is_zero():
    assert name_scores("Panadol", None, None) == (0.0, 0.0)


# ---- 8.6 / 8.7 pairing and line status (SPEC 11 table) ----

def test_same_strength_matches_reading():
    r = compare([line(strength="0.625 g")], [pack()])
    assert r.results[0].status == "MATCHES_READING" and r.results[0].pack_id == 1
    assert r.extra_pack_ids == [] and r.overall == "GREY"


def test_strength_differs_is_red():
    r = compare([line(drug_text="Panadol", strength="250mg")], [pack(brand="Panadol", generic="paracetamol", strength="500 mg")])
    assert r.results[0].status == "STRENGTH_DIFFERS" and r.overall == "RED"


def test_pack_with_no_matching_line_is_not_on_prescription():
    r = compare([line()], [pack(id=1), pack(id=2, brand="Brufen", generic="ibuprofen", strength="400mg")])
    assert r.extra_pack_ids == [2] and r.results[0].pack_id == 1 and r.overall == "AMBER"


def test_line_with_no_matching_pack_is_not_found():
    r = compare([line(drug_text="Brufen")], [pack(brand="Panadol", generic="paracetamol")])
    assert r.results[0].status == "NOT_FOUND_IN_PACKS" and r.results[0].pack_id is None
    assert r.extra_pack_ids == [1] and r.overall == "AMBER"


def test_no_packs_every_line_not_found():
    r = compare([line(1), line(2, drug_text="Brufen")], [])
    assert [x.status for x in r.results] == ["NOT_FOUND_IN_PACKS"] * 2


def test_same_generic_different_brand():
    r = compare([line(drug_text="paracetamol", strength="500mg")],
                [pack(brand="Panadol", generic="paracetamol", strength="500mg")])
    assert r.results[0].status == "SAME_GENERIC_DIFFERENT_BRAND" and r.overall == "AMBER"


def test_unsure_pairing_is_check_with_pharmacist():
    # "Augmentn" vs "Augmentin Duo": paired, but the score is between 0.6 and 0.8
    r = compare([line(drug_text="Augmentn")], [pack(brand="Augmentin Duo", generic=None)])
    assert 0.6 <= r.results[0].name_score < 0.8
    assert r.results[0].status == "CHECK_WITH_PHARMACIST" and r.results[0].pack_id == 1


def test_missing_strength_is_check_with_pharmacist():
    r = compare([line(strength=None)], [pack()])
    assert r.results[0].status == "CHECK_WITH_PHARMACIST"


def test_unreadable_unedited_line_overrides_but_keeps_pack():
    r = compare([line(legibility="unreadable")], [pack()])
    assert r.results[0].status == "CHECK_WITH_PHARMACIST" and r.extra_pack_ids == []
    r = compare([line(legibility="unreadable", edited=True)], [pack()])
    assert r.results[0].status == "MATCHES_READING"


def test_greedy_best_score_first():
    lines = [line(1, drug_text="Panadol"), line(2, drug_text="Panadol Extra")]
    packs = [pack(1, brand="Panadol Extra", generic=None, strength="625mg"), pack(2, brand="Panadol", generic=None)]
    r = compare(lines, packs)
    assert [(x.line_id, x.pack_id) for x in r.results] == [(1, 2), (2, 1)]


# ---- 8.8 overall ----

def test_overall_colour():
    assert overall_colour(["MATCHES_READING", "NO_ALERT_FOUND", "OK"]) == "GREY"
    assert overall_colour(["MATCHES_READING", "UNKNOWN"]) == "AMBER"
    assert overall_colour(["EXPIRES_SOON", "ALERT_MATCH"]) == "RED"
    assert overall_colour(["EXPIRED"]) == "RED"


def test_pack_alert_and_expiry_count_in_overall():
    assert compare([line()], [pack(alert="ALERT_MATCH")]).overall == "RED"
    assert compare([line()], [pack(expiry="EXPIRES_SOON")]).overall == "AMBER"


# ---- B1: extra cases, expected values from SPEC 8.4 ----

@pytest.mark.parametrize("a, b, expected", [
    ("1 g", "1000mg", "SAME"),
    ("250 mcg", "0.25mg", "SAME"),
])
def test_b1_strength_unit_conversion(a, b, expected):
    assert strength_compare(a, b) == expected
