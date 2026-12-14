"""Tests for src/renal.py."""
import math
import os
import sys
import pytest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from renal import crcl_cockcroft_gault, renal_category, calculate_ibw


def test_normal_weight_patient():
    result = crcl_cockcroft_gault(age=65, actual_weight_kg=70, height_cm=175, sex="male", scr_mg_dl=1.0)
    assert result["crcl_ml_min"] == pytest.approx(72.9, abs=0.5)
    assert result["weight_basis"] == "actual (below IBW)"


def test_obese_patient_uses_adjusted_weight():
    result = crcl_cockcroft_gault(age=65, actual_weight_kg=110, height_cm=175, sex="male", scr_mg_dl=1.0)
    assert result["weight_basis"] == "adjusted body weight (obesity correction)"
    assert result["crcl_ml_min"] == pytest.approx(89.9, abs=0.5)


def test_renal_category_boundaries():
    assert renal_category(90)["category"] == "Normal"
    assert renal_category(89.9)["category"] == "Mild"
    assert renal_category(60)["category"] == "Mild"
    assert renal_category(59.9)["category"] == "Moderate"
    assert renal_category(30)["category"] == "Moderate"
    assert renal_category(29.9)["category"] == "Severe"


def test_zero_scr_raises():
    with pytest.raises(ValueError):
        crcl_cockcroft_gault(age=65, actual_weight_kg=70, height_cm=175, sex="male", scr_mg_dl=0)


def test_negative_age_raises():
    with pytest.raises(ValueError):
        crcl_cockcroft_gault(age=-5, actual_weight_kg=70, height_cm=175, sex="male", scr_mg_dl=1.0)


def test_zero_weight_raises():
    with pytest.raises(ValueError):
        crcl_cockcroft_gault(age=65, actual_weight_kg=0, height_cm=175, sex="male", scr_mg_dl=1.0)


def test_invalid_sex_raises():
    with pytest.raises(ValueError):
        crcl_cockcroft_gault(age=65, actual_weight_kg=70, height_cm=175, sex="other", scr_mg_dl=1.0)


def test_negative_crcl_category_raises():
    with pytest.raises(ValueError):
        renal_category(-5)


@pytest.mark.parametrize("bad_val", [float("nan"), float("inf"), float("-inf"), True])
def test_non_finite_and_bool_inputs_rejected(bad_val):
    with pytest.raises(ValueError):
        crcl_cockcroft_gault(age=65, actual_weight_kg=70, height_cm=175, sex="male", scr_mg_dl=bad_val)
    with pytest.raises(ValueError):
        calculate_ibw(height_cm=bad_val, sex="male")
    with pytest.raises(ValueError):
        renal_category(bad_val)


def test_pediatric_age_rejected_outside_adult_scope():
    with pytest.raises(ValueError, match="adult"):
        crcl_cockcroft_gault(age=5, actual_weight_kg=20, height_cm=110, sex="male", scr_mg_dl=0.5)



def test_actual_weight_used_between_ibw_and_1p3_ibw_matches_bauer_examples():
    """Bauer's worked examples report CrCl 115 and 44 mL/min; both reproduce with ACTUAL
    weight and not with IBW (103.6 and 38.0). data/heldout_pk_cases.csv H_G3/H_G4."""
    a = crcl_cockcroft_gault(age=20, actual_weight_kg=76, height_cm=172.72, sex="male", scr_mg_dl=1.1)
    assert a["crcl_ml_min"] == pytest.approx(115.2, abs=0.2)
    assert a["weight_basis"].startswith("actual (not obese")
    b = crcl_cockcroft_gault(age=80, actual_weight_kg=80, height_cm=172.72, sex="male", scr_mg_dl=1.5)
    assert b["crcl_ml_min"] == pytest.approx(44.4, abs=0.2)
    assert b["weight_basis"].startswith("actual (not obese")


def test_weight_basis_changes_only_above_1p3_ibw():
    ibw = calculate_ibw(175, "male")
    at_limit = crcl_cockcroft_gault(65, 1.3 * ibw, 175, "male", 1.0)
    above = crcl_cockcroft_gault(65, 1.3 * ibw + 0.5, 175, "male", 1.0)
    assert at_limit["weight_basis"].startswith("actual")
    assert above["weight_basis"].startswith("adjusted")
