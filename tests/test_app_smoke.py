"""Smoke tests for the Streamlit app: every showcase preset and a set of edge-case
inputs must render without an exception or an error banner."""
import os

import pytest
from streamlit.testing.v1 import AppTest

APP = os.path.join(os.path.dirname(__file__), "..", "app.py")


def _fresh():
    at = AppTest.from_file(APP, default_timeout=60)
    at.run()
    return at


def _assert_clean(at):
    assert not at.exception, [e.value for e in at.exception]
    assert not at.error, [e.value for e in at.error]


def test_initial_load_is_clean():
    at = _fresh()
    _assert_clean(at)
    assert [t.label for t in at.tabs] == ["Single patient", "Batch (CSV)", "Verification"]


def test_every_preset_renders():
    at = _fresh()
    presets = list(at.selectbox(key="preset_choice").options)
    assert len(presets) >= 5
    for name in presets:
        at.selectbox(key="preset_choice").select(name).run()
        _assert_clean(at)


@pytest.mark.parametrize(
    "age,scr,weight,drugs",
    [
        (18, 0.5, 40.0, ["Vancomycin"]),
        (95, 6.0, 45.0, ["Gentamicin", "Vancomycin"]),
        (40, 0.1, 150.0, ["Digoxin"]),
        (70, 1.2, 1.0, ["Phenytoin"]),
    ],
)
def test_edge_inputs_do_not_crash(age, scr, weight, drugs):
    at = _fresh()
    at.number_input(key="pt_age").set_value(age)
    at.number_input(key="pt_scr").set_value(scr)
    at.number_input(key="pt_weight").set_value(weight)
    at.multiselect(key="pt_drugs").set_value(drugs)
    at.run()
    _assert_clean(at)
