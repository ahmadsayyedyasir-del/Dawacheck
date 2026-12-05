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


# ---- every result explains itself ----

def test_reasons_explain_the_decision():
    r = compare([line(1), line(2, drug_text="Brufen", strength="400mg"), line(3, drug_text="Zyrtec", strength="10mg")],
                [pack(1), pack(2, brand="Brufen", generic="ibuprofen", strength="200mg"),
                 pack(3, brand="Panadol", generic="paracetamol", strength="500mg")])
    by_line = {x.line_id: x for x in r.results}
    assert by_line[1].status == "MATCHES_READING" and "625mg = 625mg" in by_line[1].reason
    assert by_line[2].status == "STRENGTH_DIFFERS" and "prescription 400mg, pack 200mg" in by_line[2].reason
    assert by_line[3].status == "NOT_FOUND_IN_PACKS" and "best was" in by_line[3].reason


def test_reason_for_generic_substitute_and_unreadable_line():
    r = compare([line(1, drug_text="amoxicillin clavulanate")], [pack(1, brand="Amoclan")])
    assert r.results[0].status == "SAME_GENERIC_DIFFERENT_BRAND" and "Amoclan" in r.results[0].reason
    r = compare([line(1, legibility="unreadable")], [pack(1)])
    assert r.results[0].status == "CHECK_WITH_PHARMACIST" and "unreadable" in r.results[0].reason
    r = compare([line(1)], [])
    assert r.results[0].reason == "No pack photo was added."


@pytest.mark.parametrize("a, b, expected", [
    ("2.5mg/5ml", "2.5 mg / 5 ml", "SAME"),
    ("2.5mg/5ml", "0.5mg/ml", "SAME"),
    ("125mg/5ml", "250mg/5ml", "DIFFERS"),
    ("2.5mg/5ml", "2.5mg", "UNCLEAR"),      # volume missing on one side: never guessed
    ("500/125mg", "500/125mg", "SAME"),     # tablet combinations still compared as text
])
def test_liquid_concentrations(a, b, expected):
    assert strength_compare(a, b) == expected


def test_hydrochloride_suffix_ignored_in_names():
    assert name_norm("Levocetirizine 2HCl") == name_norm("Syp Levocetirizine 2.5mg/5ml") == "levocetirizine"


def test_partial_unedited_line_is_not_a_match():
    # A "partial" reading is the model's best guess at the handwriting: unedited, it never counts as a match.
    r = compare([line(legibility="partial")], [pack()])
    assert r.results[0].status == "CHECK_WITH_PHARMACIST" and "only partly readable" in r.results[0].reason
    assert r.overall == "AMBER"
    r = compare([line(legibility="partial", edited=True)], [pack()])  # the user corrected it
    assert r.results[0].status == "MATCHES_READING"


def test_empty_name_is_never_compared():
    for edited in (False, True):
        r = compare([line(drug_text="", legibility="unreadable", edited=edited)], [pack()])
        assert r.results[0].status == "CHECK_WITH_PHARMACIST" and "could not be read" in r.results[0].reason
        assert r.results[0].pack_id is None and r.extra_pack_ids == [1]


# ---- whole-word names ----

OMEGA_GENERIC = "Omeprazole enteric coated pellets eq. to Omeprazole"


def test_whole_word_name_inside_a_long_generic_is_strong():
    b, g = name_scores("Cap Omeprazole", "Omega", OMEGA_GENERIC)
    assert g >= 0.8
    r = compare([line(drug_text="Cap Omeprazole", strength="20mg")],
                [pack(brand="Omega", generic=OMEGA_GENERIC, strength="20 mg")])
    assert r.results[0].pack_id == 1 and r.results[0].status == "SAME_GENERIC_DIFFERENT_BRAND"


def test_exact_name_still_beats_a_whole_word_match():
    packs = [pack(1, brand=None, generic=OMEGA_GENERIC), pack(2, brand=None, generic="Omeprazole")]
    r = compare([line(drug_text="Omeprazole")], packs)
    assert r.results[0].pack_id == 2 and r.extra_pack_ids == [1]


@pytest.mark.parametrize("rx, pack_name", [
    ("Omeprazole", "Esomeprazole"),            # look-alike: a different medicine
    ("Omeprazole", "Esomeprazole magnesium"),
    ("Cetirizine", "Levocetirizine"),
    ("Loratadine", "Desloratadine"),
    ("Omepra", OMEGA_GENERIC),                 # part of a word is not a whole word
])
def test_look_alike_and_partial_words_never_pair(rx, pack_name):
    r = compare([line(drug_text=rx, strength="20mg")], [pack(brand=None, generic=pack_name, strength="20mg")])
    assert r.results[0].pack_id is None and r.results[0].status == "NOT_FOUND_IN_PACKS"


def test_variant_word_is_not_a_whole_word_match():
    b, _ = name_scores("Panadol", "Panadol Extra", None)
    assert b < 0.8  # still only a look-alike score: a pharmacist must confirm
    r = compare([line(drug_text="Panadol", strength="500mg")], [pack(brand="Panadol Extra", generic=None, strength="500mg")])
    assert r.results[0].status == "CHECK_WITH_PHARMACIST"


def test_handwriting_typo_still_pairs():
    r = compare([line(drug_text="Augmentn")], [pack()])
    assert r.results[0].pack_id == 1 and r.results[0].status == "MATCHES_READING"


# ---- confidence: "clear" below 90% counts as partial ----

def test_clear_line_below_90_percent_is_treated_as_partial():
    lo = LineIn(1, 1, "Augmentin", "625mg", "clear", False, 0.85)
    r = compare([lo], [pack()])
    assert r.results[0].status == "CHECK_WITH_PHARMACIST" and "only partly readable" in r.results[0].reason
    assert compare([LineIn(1, 1, "Augmentin", "625mg", "clear", False, 0.9)], [pack()]).results[0].status == "MATCHES_READING"
    # the user corrected (edited) the line: compared as normal
    assert compare([LineIn(1, 1, "Augmentin", "625mg", "clear", True, 0.5)], [pack()]).results[0].status == "MATCHES_READING"
