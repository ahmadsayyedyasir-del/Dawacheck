import json

import pytest

from app.services import brand_generic as bg
from app.services.brand_generic import SEED_PATH, lookup_generic

ENTRIES = json.loads(SEED_PATH.read_text(encoding="utf-8"))["entries"]


def test_exact_match():
    assert lookup_generic("Panadol") == "paracetamol"


@pytest.mark.parametrize("text", ["PANADOL", "panadol", "PaNaDoL"])
def test_case_insensitive(text):
    assert lookup_generic(text) == "paracetamol"


def test_extra_spaces():
    assert lookup_generic("  Pana dol  ") == "paracetamol"


def test_typo_pandol():
    assert lookup_generic("Pandol") == "paracetamol"


def test_typo_augmentn():
    assert lookup_generic("Augmentn") == "amoxicillin + clavulanic acid"


def test_typo_ventolen():
    assert lookup_generic("Ventolen") == "salbutamol"


def test_form_word_and_strength_ignored():
    assert lookup_generic("Tab Panadol 500mg") == "paracetamol"


def test_combination_generic_exact():
    assert lookup_generic("Septran") == "trimethoprim + sulfamethoxazole"


def test_unknown_brand_none():
    assert lookup_generic("Xyzzyq") is None


def test_empty_none():
    assert lookup_generic("") is None


def test_none_input():
    assert lookup_generic(None) is None


def test_blank_spaces_none():
    assert lookup_generic("   ") is None


def test_only_strength_none():
    assert lookup_generic("500mg") is None


def test_short_name_needs_exact():
    assert lookup_generic("Pan") is None


def test_tie_different_generics_none(monkeypatch):
    monkeypatch.setattr(bg, "_table", lambda: {"brandax": "alpha", "brandex": "beta"})
    assert lookup_generic("Brandox") is None


def test_tie_same_generic_returns_it(monkeypatch):
    monkeypatch.setattr(bg, "_table", lambda: {"brandax": "alpha", "brandex": "alpha"})
    assert lookup_generic("Brandox") == "alpha"


def test_exact_beats_close_neighbour(monkeypatch):
    monkeypatch.setattr(bg, "_table", lambda: {"brandax": "alpha", "brandex": "beta"})
    assert lookup_generic("Brandax") == "alpha"


def test_seed_entry_count():
    assert 60 <= len(ENTRIES) <= 80


def test_seed_fields_present():
    for e in ENTRIES:
        assert e["brand"].strip() and e["generic"].strip() and e["source"].strip()


def test_seed_sources_are_urls():
    assert all(e["source"].startswith("https://") for e in ENTRIES)


def test_seed_no_duplicate_brands():
    keys = [bg._normalise(e["brand"]) for e in ENTRIES]
    assert len(keys) == len(set(keys))


def test_every_seed_brand_resolves_to_its_generic():
    for e in ENTRIES:
        assert lookup_generic(e["brand"]) == e["generic"], e["brand"]
