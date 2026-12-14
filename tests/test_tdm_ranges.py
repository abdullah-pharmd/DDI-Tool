"""Every therapeutic range shown to a user must have a recorded source (src/tdm.py)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from tdm import THERAPEUTIC_RANGES, RANGE_SOURCES, interpret_tdm


def test_every_range_has_a_source_and_every_source_a_range():
    ranges = {(d, m) for d, ms in THERAPEUTIC_RANGES.items() for m in ms}
    assert ranges == set(RANGE_SOURCES)
    assert all(len(s) > 40 for s in RANGE_SOURCES.values())


def test_unsourced_bounds_are_none_not_guessed():
    # The gentamicin label states upper limits only.
    assert THERAPEUTIC_RANGES["gentamicin"]["peak"][0] is None
    assert THERAPEUTIC_RANGES["gentamicin"]["trough"][0] is None
    assert THERAPEUTIC_RANGES["gentamicin"]["peak"][1] == 12.0
    assert THERAPEUTIC_RANGES["gentamicin"]["trough"][1] == 2.0


def test_digoxin_has_a_single_range_matching_the_label():
    assert THERAPEUTIC_RANGES["digoxin"]["post_distribution"] == (0.5, 2.0, "ng/mL")


def test_phenytoin_and_vancomycin_ranges():
    assert THERAPEUTIC_RANGES["phenytoin"]["total_steady_state"][:2] == (10.0, 20.0)
    assert THERAPEUTIC_RANGES["phenytoin"]["free_steady_state"][:2] == (1.0, 2.0)
    assert THERAPEUTIC_RANGES["vancomycin"]["auc24"][:2] == (400.0, 600.0)


def test_interpret_returns_source_and_upper_limit_caveat():
    r = interpret_tdm("gentamicin", 3.0, "trough", "mg/L")
    assert r["status"] == "above range"
    assert r["source"] == RANGE_SOURCES[("gentamicin", "trough")]
    assert any("upper limit only" in x for x in r["limitations"])
    r = interpret_tdm("gentamicin", 3.0, "peak", "mg/L")
    assert r["status"] == "within range"          # not above the labelled 12 mg/L limit
    assert interpret_tdm("digoxin", 1.5, "post_distribution", "ng/mL")["status"] == "within range"
    assert interpret_tdm("digoxin", 2.5, "post_distribution", "ng/mL")["status"] == "above range"
    assert interpret_tdm("digoxin", 0.4, "post_distribution", "ng/mL")["status"] == "below range"


def test_missing_type_or_unit_is_indeterminate():
    assert interpret_tdm("gentamicin", 5.0)["status"] == "indeterminate"
    assert interpret_tdm("gentamicin", 5.0, "peak")["status"] == "indeterminate"
    assert interpret_tdm("gentamicin", float("nan"), "peak", "mg/L")["status"] == "indeterminate"
