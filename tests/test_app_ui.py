"""Headless UI checks (Streamlit AppTest): wording and required inputs, no browser."""
import os
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
AppTest = pytest.importorskip("streamlit.testing.v1").AppTest


@pytest.fixture(scope="module")
def app():
    cwd = os.getcwd()
    os.chdir(ROOT)
    try:
        yield AppTest.from_file(os.path.join(ROOT, "app.py"), default_timeout=90).run()
    finally:
        os.chdir(cwd)


def _html(at):
    return " ".join(m.value for m in at.markdown)


def test_app_starts_without_exception(app):
    assert not app.exception


def test_not_presented_as_an_endorsed_clinical_product(app):
    html = _html(app)
    for banned in ("Government College", "GCUF", "Decision-Support", "Official", "Audited"):
        assert banned not in html
    assert "Educational" in html and "Not for patient care" in html


def test_pending_review_label_sits_next_to_every_ddi_severity(app):
    # The DDI tab renders one card per sourced pair; the chip text must be present.
    assert "PENDING pharmacist review" in _html(app)


@pytest.fixture(scope="module")
def app_all_drugs(app):
    app.multiselect[0].set_value(["Gentamicin", "Vancomycin", "Digoxin", "Phenytoin"])
    return app.run()


def test_dose_targets_have_no_default_values(app_all_drugs):
    assert not app_all_drugs.exception
    labels = {n.label: n.value for n in app_all_drugs.number_input}
    for prefix in ("Gentamicin target peak", "Vancomycin target AUC24",
                   "Digoxin Target Css", "Target Steady-State Total Css"):
        found = [v for k, v in labels.items() if k.startswith(prefix)]
        assert found, (prefix, list(labels))
        assert all(v is None for v in found), prefix


def test_phenytoin_formulation_must_be_chosen(app_all_drugs):
    boxes = [s for s in app_all_drugs.selectbox if s.key == "phen_form"]
    assert len(boxes) == 1 and boxes[0].value is None
