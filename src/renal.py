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


def crcl_cockcroft_gault(age: int, actual_weight_kg: float, height_cm: float,
                          sex: str, scr_mg_dl: float) -> dict:
    """
    Cockcroft-Gault CrCl with obesity-aware weight selection.
    Source: Cockcroft DW, Gault MH. Nephron. 1976;16(1):31-41.
    Weight: actual weight up to 1.3 x IBW; adjusted body weight (IBW + 0.4 x
    excess) above 1.3 x IBW (Bauer 2nd ed. Ch.3 p.56 convention as used in its
    worked examples; the textbook is not in this repository).
    KNOWN LIMITATION: Bauer uses the Salazar-Corcoran equation, not
    Cockcroft-Gault with adjusted weight, for obese patients; that equation is
    NOT implemented here (held-out case H_V4_OBESE still diverges).
    NOT valid in acute kidney injury (unstable SCr) or extremes of muscle mass.
    """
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

    # Weight basis. Up to 1.3 x IBW (not obese) the ACTUAL weight is used; only
    # above 1.3 x IBW is the adjusted body weight used. Versions before this
    # change used IBW in the 1.0-1.3 x IBW band, which disagreed with Bauer's
    # worked examples: Bauer reports CrCl 115 mL/min (20 y, 76 kg, 172.7 cm,
    # SCr 1.1) and 44 mL/min (80 y, 80 kg, 172.7 cm, SCr 1.5) and both
    # reproduce exactly with ACTUAL weight (115.2 and 44.4) but not with IBW
    # (103.6 and 38.0). See data/heldout_pk_cases.csv, H_G3_E2E_CRCL / H_G4_E2E_CRCL.
    ibw = calculate_ibw(height_cm, sex)
    if actual_weight_kg <= ibw:
        weight_used, weight_basis = actual_weight_kg, "actual (below IBW)"
    elif actual_weight_kg <= 1.3 * ibw:
        weight_used, weight_basis = actual_weight_kg, "actual (not obese: within 1.3 x IBW)"
    else:
        weight_used = ibw + 0.4 * (actual_weight_kg - ibw)
        weight_basis = "adjusted body weight (obesity correction)"

    sex_factor = 0.85 if sex == "female" else 1.0
    crcl = ((140 - age) * weight_used * sex_factor) / (72 * scr_mg_dl)
    return {
        "crcl_ml_min": round(crcl, 1),
        "weight_used_kg": round(weight_used, 1),
        "weight_basis": weight_basis,
        "reference": "Cockcroft DW, Gault MH. Nephron. 1976;16(1):31-41.",
    }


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
