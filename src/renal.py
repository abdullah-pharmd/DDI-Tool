"""
Module 2 — Renal Function
Source: Cockcroft DW, Gault MH. Nephron. 1976;16(1):31-41. (CrCl equation)
        FDA Guidance for Industry, "Pharmacokinetics in Patients with Impaired
        Renal Function," Table 1, p.7. (category thresholds)
        Bauer LA, Applied Clinical Pharmacokinetics, 2nd ed., Ch.3 p.56 (weight rule)
        Winter M, Basic Clinical Pharmacokinetics, 6th ed., Ch.3 p.104-105 Eq.3.9
"""


import math


def _require_finite(**values):
    """Rejects NaN/inf/non-numeric inputs, which would otherwise slip past
    ordinary <=/>= range checks (every comparison with NaN is False)."""
    for name, v in values.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
            raise ValueError(f"{name} must be a finite number")


def calculate_ibw(height_cm: float, sex: str) -> float:
    """Ideal body weight, Devine formula (kg)."""
    _require_finite(height_cm=height_cm)
    if height_cm <= 0:
        raise ValueError("height_cm must be positive")
    if sex not in ("male", "female"):
        raise ValueError("sex must be 'male' or 'female'")
    height_in = height_cm / 2.54
    inches_over_5ft = max(height_in - 60, 0)
    return (50.0 if sex == "male" else 45.5) + 2.3 * inches_over_5ft


def _validate_adult_patient(age: int, actual_weight_kg: float, height_cm: float,
                            sex: str, scr_mg_dl: float) -> float:
    """Shared finite/adult/unit input validation; returns Devine IBW (kg)."""
    _require_finite(age=age, actual_weight_kg=actual_weight_kg, scr_mg_dl=scr_mg_dl)
    if age <= 0 or age > 130:
        raise ValueError("age must be a plausible positive value")
    if age < 18:
        raise ValueError("age < 18: Cockcroft-Gault and the adult PK equations "
                         "used here are outside their supported population")
    if actual_weight_kg <= 0:
        raise ValueError("actual_weight_kg must be positive")
    if scr_mg_dl <= 0:
        raise ValueError("scr_mg_dl must be positive (division by zero otherwise)")
    if sex not in ("male", "female"):
        raise ValueError("sex must be 'male' or 'female'")
    return calculate_ibw(height_cm, sex)


def crcl_cockcroft_gault(age: int, actual_weight_kg: float, height_cm: float,
                          sex: str, scr_mg_dl: float,
                          overweight_policy: str = "ibw") -> dict:
    """
    Cockcroft-Gault CrCl with obesity-aware weight selection.
    Source: Cockcroft DW, Gault MH. Nephron. 1976;16(1):31-41.
    overweight_policy: 'ibw' (v0.2.0 default when IBW < weight <= 1.3*IBW) or
    'actual' (Bauer Ch.4-5 non-obese actual-weight convention when <= 1.3*IBW).
    NOT valid in acute kidney injury (unstable SCr) or extremes of muscle mass.
    """
    if overweight_policy not in ("ibw", "actual"):
        raise ValueError("overweight_policy must be 'ibw' or 'actual'")
    ibw = _validate_adult_patient(age, actual_weight_kg, height_cm, sex, scr_mg_dl)

    if actual_weight_kg <= ibw:
        weight_used, weight_basis = actual_weight_kg, "actual (below IBW)"
    elif actual_weight_kg <= 1.3 * ibw:
        if overweight_policy == "actual":
            weight_used, weight_basis = actual_weight_kg, "actual (non-obese, <= 1.3x IBW)"
        else:
            weight_used, weight_basis = ibw, "IBW"
    else:
        weight_used = ibw + 0.4 * (actual_weight_kg - ibw)
        weight_basis = "adjusted body weight (obesity correction)"

    sex_factor = 0.85 if sex == "female" else 1.0
    crcl = ((140 - age) * weight_used * sex_factor) / (72 * scr_mg_dl)
    return {
        "crcl_ml_min": round(crcl, 1),
        "weight_used_kg": round(weight_used, 1),
        "weight_basis": weight_basis,
        "method": "cockcroft_gault",
        "reference": "Cockcroft DW, Gault MH. Nephron. 1976;16(1):31-41.",
    }


def crcl_salazar_corcoran(age: int, actual_weight_kg: float, height_cm: float,
                          sex: str, scr_mg_dl: float) -> dict:
    """
    Salazar-Corcoran CrCl equation for obese adult patients (>30% over IBW).
    Source: Salazar DE, Corcoran GB. Am J Med. 1988;84(6):1053-1060;
            Bauer LA, Applied Clinical Pharmacokinetics, 2nd ed., Ch.3 p.56.
    """
    _validate_adult_patient(age, actual_weight_kg, height_cm, sex, scr_mg_dl)
    h_m = height_cm / 100.0
    if sex == "male":
        crcl = ((137 - age) * (0.285 * actual_weight_kg + 12.1 * (h_m ** 2))) / (51.0 * scr_mg_dl)
    else:
        crcl = ((146 - age) * (0.287 * actual_weight_kg + 9.74 * (h_m ** 2))) / (60.0 * scr_mg_dl)
    return {
        "crcl_ml_min": round(crcl, 1),
        "crcl_ml_min_unrounded": crcl,
        "weight_used_kg": round(actual_weight_kg, 1),
        "weight_basis": "Salazar-Corcoran (obese FFM equation)",
        "method": "salazar_corcoran",
        "reference": "Salazar DE, Corcoran GB. Am J Med. 1988;84(6):1053-1060; Bauer LA, 2nd ed., Ch.3 p.56.",
    }


def estimate_adult_crcl(age: int, actual_weight_kg: float, height_cm: float,
                        sex: str, scr_mg_dl: float,
                        overweight_policy: str = "ibw",
                        obese_method: str = "cockcroft_gault_abw") -> dict:
    """
    Unified adult CrCl dispatcher supporting v0.2.0 baseline and v0.4.0 Bauer
    policies (non-obese overweight actual weight + obese Salazar-Corcoran).
    """
    if overweight_policy not in ("ibw", "actual"):
        raise ValueError("overweight_policy must be 'ibw' or 'actual'")
    if obese_method not in ("cockcroft_gault_abw", "salazar_corcoran"):
        raise ValueError("obese_method must be 'cockcroft_gault_abw' or 'salazar_corcoran'")
    ibw = _validate_adult_patient(age, actual_weight_kg, height_cm, sex, scr_mg_dl)
    if actual_weight_kg > 1.3 * ibw and obese_method == "salazar_corcoran":
        return crcl_salazar_corcoran(age, actual_weight_kg, height_cm, sex, scr_mg_dl)
    return crcl_cockcroft_gault(
        age, actual_weight_kg, height_cm, sex, scr_mg_dl,
        overweight_policy=overweight_policy,
    )


def renal_category(crcl_ml_min: float) -> dict:
    """
    Categorize CrCl per FDA renal-impairment dosing guidance thresholds.
    Source: FDA Guidance for Industry, "Pharmacokinetics in Patients with Impaired
    Renal Function," Table 1, p.7.
    Used for Module 5's categorical dose-adjustment logic only -- each drug's own
    clearance equation (Module 4) uses continuous CrCl directly, not this category.
    """
    _require_finite(crcl_ml_min=crcl_ml_min)
    if crcl_ml_min < 0:
        raise ValueError("crcl_ml_min cannot be negative")
    if crcl_ml_min >= 90:
        category = "Normal"
    elif crcl_ml_min >= 60:
        category = "Mild"
    elif crcl_ml_min >= 30:
        category = "Moderate"
    else:
        category = "Severe"
    return {
        "category": category,
        "crcl_ml_min": crcl_ml_min,
        "reference": "FDA Guidance for Industry, Pharmacokinetics in Patients with "
                      "Impaired Renal Function, Table 1, p.7",
    }
