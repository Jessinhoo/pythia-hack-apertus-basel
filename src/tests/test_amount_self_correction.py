"""Corrections inside one turn: the corrected amount wins (eval cases E26, E29)."""
from core import dialog


def test_negated_amount_is_not_read():
    found = dialog._extract("Moment, nein, sorry, ich habe 1000 Franchise, nicht 500.")[0]
    assert found == {"franchise": 1000.0}


def test_self_correction_replaces_previous_amount():
    found = dialog._extract("Et la facture est de 4000 francs. Non pardon, 3400.")[0]
    assert found == {"costs": 3400.0}


def test_remaining_franchise_is_not_the_franchise():
    found = dialog._extract("Meine Abrechnung sagt, es seien noch 1300 Franken Franchise offen.")[0]
    assert found.get("franchise") != 1300.0
