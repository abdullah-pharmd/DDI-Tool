"""
Module 4 — Pharmacokinetic Engine
Two paths: linear/first-order (gentamicin, vancomycin, digoxin) and
nonlinear/Michaelis-Menten (phenytoin). See docs/drug_selection.md for rationale.

Weight-basis corrections: per pk_reference_values.csv's "General obesity trigger
threshold" row, the drug-specific corrected weight formula ONLY applies when
actual weight exceeds IBW by >30% (obesity trigger) -- otherwise, ACTUAL weight is
used directly. An earlier draft of this file applied the corrected formula
unconditionally, which broke the Stage 21 validation cases (patient was not obese,
so actual weight was the correct basis) -- caught and fixed before this was shipped.
"""
from renal import calculate_ibw, _require_finite

# Tool-scope window for a TOTAL phenytoin steady-state target (mg/L). This is a
# software limit matching the UI input range, not a clinical recommendation.
PHENYTOIN_SUPPORTED_CSS_MG_L = (5.0, 25.0)


def _weight_basis(actual_weight_kg: float, ibw: float, obese_formula) -> float:
    """Applies the >30%-over-IBW obesity trigger uniformly across drugs."""
    if actual_weight_kg > 1.3 * ibw:
        return obese_formula(actual_weight_kg, ibw)
    return actual_weight_kg


def gentamicin_pk(weight_kg: float, crcl_ml_min: float, height_cm: float, sex: str,
                   cpeak_target: float = None) -> dict:
    """
    Source: Bauer LA, Applied Clinical Pharmacokinetics, 2nd ed.
            ke: p.110, Fig.4-2 p.105. CL=ke x Vd: Table 4-2B, p.114.
            Obesity Vd correction: V=0.26 x [IBW + 0.4(TBW-IBW)], Ch.4 p.108,111,125
            -- applies ONLY when weight_kg >30% over IBW; otherwise Vd=0.26*actual.
    cpeak_target (mg/L) has NO default: no cited source for a universal peak
    target was found (the FDA label gives only an upper limit, see src/tdm.py),
    so the caller must choose it. Without it loading_dose_mg is None.
    NOT valid for hemodialysis patients (p.162) or rapidly changing renal function.
    KNOWN GAP: obese-patient CrCl should use Salazar-Corcoran equation instead of
    Cockcroft-Gault -- not yet sourced.
    """
    _require_finite(weight_kg=weight_kg, crcl_ml_min=crcl_ml_min)
    if weight_kg <= 0 or crcl_ml_min < 0:
        raise ValueError("weight_kg must be positive and crcl_ml_min non-negative")
    if cpeak_target is not None:
        _require_finite(cpeak_target=cpeak_target)
        if cpeak_target <= 0:
            raise ValueError("cpeak_target must be positive")
    ibw = calculate_ibw(height_cm, sex)
    weight_for_vd = _weight_basis(weight_kg, ibw, lambda w, i: i + 0.4 * (w - i))
    vd_l = 0.26 * weight_for_vd
    ke = 0.00293 * crcl_ml_min + 0.014
    cl_l_hr = ke * vd_l
    half_life_hr = 0.693 / ke
    loading_dose_mg = None if cpeak_target is None else round(cpeak_target * vd_l, 1)
    return {
        "vd_l": round(vd_l, 2), "weight_used_for_vd_kg": round(weight_for_vd, 1),
        "ke_per_hr": round(ke, 4), "cl_l_hr": round(cl_l_hr, 2),
        "half_life_hr": round(half_life_hr, 2),
        "loading_dose_mg": loading_dose_mg,
        "reference": "Bauer LA, Applied Clinical Pharmacokinetics, 2nd ed., "
                      "ke: p.110/Fig.4-2 p.105; CL=keV: Table 4-2B p.114; "
                      "Obesity Vd correction: Ch.4 p.108,111,125",
    }


def vancomycin_pk(weight_kg: float, crcl_ml_min: float, height_cm: float, sex: str,
                   auc24_target: float = None) -> dict:
    """
    AUC-guided (primary model per data_strategy.md / ASHP-IDSA 2020).
    Source: Bauer LA, Applied Clinical Pharmacokinetics, 2nd ed., Ch.5, p.212/215.
    Bug #1 (Stage 8A): CL equation outputs mL/min, converted to L/hr before use.
    Bug #2 (Stage 21 validation): nonrenal constant scales with weight
    (0.05*weight_kg), not flat +0.05 mL/min -- verified against Bauer Examples 1-2
    (V1: 70kg/CrCl97 -> t1/2=7.98h vs reported 8h; V2: 70kg/CrCl25 -> t1/2=27.11h
    vs reported 27h).
    Weight basis: CLEARANCE uses actual (total) body weight always (kidney
    hypertrophy in obesity, Ch.5 p.212-213). Vd normally uses actual weight too;
    Vd = 0.7 L/kg x IBW ONLY applies if weight is >30% over IBW (obesity
    correction, Ch.5 p.216,229) -- this was verified against Bauer's own worked
    examples, where the patient (70kg actual vs 73kg IBW, NOT obese) used actual
    weight for Vd (49L = 0.7*70), not IBW (which would give 51.1L).
    auc24_target (mg*h/L) has NO default. The consensus guideline suggests an
    AUC24 of 400-600 mg*h/L for serious MRSA infection (Rybak 2020); it does not
    name 500, so the caller must choose a value. Without it daily_dose_mg is None.
    NOT valid for hemodialysis patients, rapidly changing renal function, or
    >30% over IBW (Matzke Nomogram not valid there per source).
    """
    _require_finite(weight_kg=weight_kg, crcl_ml_min=crcl_ml_min)
    if weight_kg <= 0 or crcl_ml_min < 0:
        raise ValueError("weight_kg must be positive and crcl_ml_min non-negative")
    if auc24_target is not None:
        _require_finite(auc24_target=auc24_target)
        if auc24_target <= 0:
            raise ValueError("auc24_target must be positive")
    ibw = calculate_ibw(height_cm, sex)
    weight_for_vd = _weight_basis(weight_kg, ibw, lambda w, i: i)  # obese -> IBW
    vd_l = 0.7 * weight_for_vd
    cl_ml_min = 0.695 * crcl_ml_min + 0.05 * weight_kg  # CL always uses actual weight
    cl_l_hr = cl_ml_min * 60 / 1000
    k = cl_l_hr / vd_l
    half_life_hr = 0.693 / k
    daily_dose_mg = None if auc24_target is None else round(auc24_target * cl_l_hr, 0)
    return {
        "vd_l": round(vd_l, 2), "weight_used_for_vd_kg": round(weight_for_vd, 1),
        "cl_ml_min": round(cl_ml_min, 2), "cl_l_hr": round(cl_l_hr, 2),
        "k_per_hr": round(k, 4), "half_life_hr": round(half_life_hr, 2),
        "half_life_hr_unrounded": half_life_hr,
        "daily_dose_mg": daily_dose_mg,
        "reference": "Bauer LA, Applied Clinical Pharmacokinetics, 2nd ed., "
                      "Ch.5, Fig.5-2 p.212, p.215; Vd obesity basis: p.212-213,216,229; "
                      "AUC24 400-600 mg*h/L range: Rybak et al. 2020 (the target itself is user-entered)",
    }


def digoxin_pk(weight_kg: float, crcl_ml_min: float, nyha_class: str,
               height_cm: float, sex: str) -> dict:
    """
    Jusko-Koup model, raw CrCl (consistent with Module 2's Cockcroft-Gault).
    Source: Bauer LA, Applied Clinical Pharmacokinetics, 2nd ed., Ch.6, p.305/312.
    ClNR depends on NYHA heart-failure class -- REQUIRED input.
    Weight basis: Vd normally uses actual weight; V=7 L/kg x IBW ONLY applies
    when weight is >30% over IBW (Ch.6 p.312-313,318) -- verified against Bauer's
    own worked example (70kg actual vs 73kg IBW, NOT obese: V=490L=7*70 actual,
    not 7*73=511L IBW).
    NOT valid for rapidly changing renal function.
    """
    _require_finite(weight_kg=weight_kg, crcl_ml_min=crcl_ml_min)
    if weight_kg <= 0 or crcl_ml_min < 0:
        raise ValueError("weight_kg must be positive and crcl_ml_min non-negative")
    if nyha_class not in ("I", "II", "III", "IV"):
        raise ValueError("nyha_class must be 'I', 'II', 'III', or 'IV'")
    ibw = calculate_ibw(height_cm, sex)
    weight_for_vd = _weight_basis(weight_kg, ibw, lambda w, i: i)  # obese -> IBW
    cl_nr_ml_min = 40.0 if nyha_class in ("I", "II") else 20.0

    vd_l = 7.0 * weight_for_vd
    cl_ml_min = 1.303 * crcl_ml_min + cl_nr_ml_min
    cl_l_hr = cl_ml_min * 60 / 1000
    k = cl_l_hr / vd_l
    half_life_hr = 0.693 / k
    return {
        "vd_l": round(vd_l, 1), "weight_used_for_vd_kg": round(weight_for_vd, 1),
        "cl_ml_min": round(cl_ml_min, 2), "cl_l_hr": round(cl_l_hr, 3),
        "k_per_hr": round(k, 5), "half_life_hr": round(half_life_hr, 1),
        "cl_nr_used": cl_nr_ml_min,
        "cl_ml_min_unrounded": cl_ml_min,
        "reference": "Bauer LA, Applied Clinical Pharmacokinetics, 2nd ed., "
                      "Ch.6, p.305/312 (Jusko-Koup, raw CrCl); Vd obesity basis: p.312-313,318",
    }


def digoxin_maintenance_dose(cl_ml_min: float, css_target_ng_ml: float,
                             bioavailability: float, tau_hr: float = 24.0) -> dict:
    """
    Maintenance dose = Css x CL x tau / F  (Bauer Ch.6 worked examples).
    Units: Css ng/mL == ug/L; CL mL/min -> L/h (x 60/1000); result in ug per tau.
    This is the downstream formula behind validation cases D1/D2 (288 and
    87 ug/day reported). Pass the UNROUNDED clearance for validation.
    """
    _require_finite(cl_ml_min=cl_ml_min, css_target_ng_ml=css_target_ng_ml,
                    bioavailability=bioavailability, tau_hr=tau_hr)
    if cl_ml_min <= 0 or css_target_ng_ml <= 0 or tau_hr <= 0:
        raise ValueError("cl_ml_min, css_target_ng_ml and tau_hr must be positive")
    if not (0 < bioavailability <= 1):
        raise ValueError("bioavailability must be in (0, 1]")
    cl_l_hr = cl_ml_min * 60 / 1000
    dose_ug = css_target_ng_ml * cl_l_hr * tau_hr / bioavailability
    return {"dose_ug_per_tau": dose_ug, "tau_hr": tau_hr,
            "equation": "Dose = Css x CL x tau / F",
            "reference": "Bauer LA, Applied Clinical Pharmacokinetics, 2nd ed., Ch.6"}


# Phenytoin salt factor S: fraction of the dispensed weight that is phenytoin.
# Free acid (suspension, chewable tablets) S = 1.0; phenytoin SODIUM (capsules,
# injection) S = 0.92, so the sodium-salt dose is the free-acid dose / 0.92.
# Sources: Bauer LA, Applied Clinical Pharmacokinetics, 2nd ed., Ch.10
# pp.503-505 (S = 0.92; worked examples Ex.1/Ex.3: 428 mg/day as the sodium
# salt); FDA labeling for Dilantin (Viatris; DailyMed set ID
# 86dd27d1-9cee-48ae-b55d-e2d2f7dbc593, section 2.4, accessed 2026-12-15)
# states the free acid form carries approximately 8% more drug than the sodium
# salt, so dose and serum-level monitoring may need adjustment when switching.
PHENYTOIN_SALT_FACTORS = {"free_acid": 1.0, "sodium_salt": 0.92}


def phenytoin_pk(weight_kg: float, css_target_mg_l: float, height_cm: float, sex: str,
                  vmax_mg_kg_day: float = 7.0, km_mg_l: float = 4.0,
                  *, formulation: str) -> dict:
    """
    Michaelis-Menten (nonlinear) kinetics.
    Source: Richens A, Dunlop A. Lancet. 1975;2(7928):247-248 (equation).
            Population Vmax/Km: Bauer p.501 (also p.20, p.491);
            confirmed in Winter p.398/402.
    formulation (REQUIRED, keyword-only): 'free_acid' (S = 1.0) or
    'sodium_salt' (S = 0.92). The Michaelis-Menten dose is a free-acid
    quantity; phenytoin sodium capsules/injection need dose / 0.92. BOTH doses
    are always returned (dose_free_acid_mg_day, dose_sodium_salt_mg_day) and
    dose_mg_day is the one for the chosen formulation. See PHENYTOIN_SALT_FACTORS.
    Weight basis: Vmax weight term uses actual weight normally; maintenance
    dosing conventionally uses IBW only in obese patients. Vd obesity correction:
    Vd = 0.7 L/kg x [IBW + 1.33(TBW-IBW)], applies only if >30% over IBW
    (Bauer Ch.10 p.492,512).
    NOT valid: non-steady-state levels, or total-level interpretation without
    winter_tozer_correction() when albumin <3.5 g/dL or CrCl <25 mL/min.
    Vmax/Km are POPULATION STARTING ESTIMATES.
    Input checks are dimensionally consistent: the target concentration (mg/L)
    is compared only with concentrations, Vmax and Km must be positive, and the
    supported target window is a tool-scope limit on TOTAL concentration.
    (An earlier version compared Css in mg/L with Vmax in mg/day -- quantities
    that cannot be ordered. That check was removed.)
    """
    _require_finite(weight_kg=weight_kg, css_target_mg_l=css_target_mg_l,
                    vmax_mg_kg_day=vmax_mg_kg_day, km_mg_l=km_mg_l)
    if formulation not in PHENYTOIN_SALT_FACTORS:
        raise ValueError(f"formulation must be one of {sorted(PHENYTOIN_SALT_FACTORS)} "
                         f"(got {formulation!r})")
    if weight_kg <= 0 or vmax_mg_kg_day <= 0 or km_mg_l <= 0:
        raise ValueError("weight_kg, vmax_mg_kg_day and km_mg_l must be positive")
    lo, hi = PHENYTOIN_SUPPORTED_CSS_MG_L
    if not (lo <= css_target_mg_l <= hi):
        raise ValueError(f"css_target_mg_l must be within the tool's supported total-"
                         f"concentration window {lo}-{hi} mg/L")
    ibw = calculate_ibw(height_cm, sex)
    weight_for_vmax = _weight_basis(weight_kg, ibw, lambda w, i: i)
    vmax_mg_day = vmax_mg_kg_day * weight_for_vmax
    free_acid_dose = (vmax_mg_day * css_target_mg_l) / (km_mg_l + css_target_mg_l)
    # Michaelis-Menten saturation: the dose must stay below Vmax for any finite
    # Css > 0. An explicit check (not `assert`) so it still runs under python -O.
    if not free_acid_dose < vmax_mg_day:
        raise RuntimeError("internal consistency error: phenytoin dose >= Vmax")
    sodium_salt_dose = free_acid_dose / PHENYTOIN_SALT_FACTORS["sodium_salt"]
    chosen_dose = free_acid_dose if formulation == "free_acid" else sodium_salt_dose

    weight_for_vd = _weight_basis(weight_kg, ibw, lambda w, i: i + 1.33 * (w - i))
    vd_l = 0.7 * weight_for_vd
    return {
        "vmax_mg_day": round(vmax_mg_day, 0), "km_mg_l": km_mg_l,
        "css_target_mg_l": css_target_mg_l,
        "formulation": formulation,
        "salt_factor": PHENYTOIN_SALT_FACTORS[formulation],
        "dose_mg_day": round(chosen_dose, 1),
        "dose_free_acid_mg_day": round(free_acid_dose, 1),
        "dose_sodium_salt_mg_day": round(sodium_salt_dose, 1),
        "vd_l": round(vd_l, 1),
        "weight_used_kg": round(weight_for_vmax, 1),
        "reference": "Richens & Dunlop 1975 (equation); "
                      "Bauer p.501, Winter p.398/402 (population Vmax/Km); "
                      "salt factor S = 0.92 (sodium salt): Bauer Ch.10 pp.503-505 and "
                      "Dilantin FDA labeling sec. 2.4 (~8% more drug as free acid); "
                      "Vd obesity basis: Bauer Ch.10 p.492,512",
    }


def winter_tozer_correction(c_measured_mg_l: float, albumin_g_dl: float,
                             severe_renal_impairment: bool) -> dict:
    """
    Correct total phenytoin level for low albumin (and renal impairment if present).
    Source: Bauer p.489; Winter p.406 Eq.14.2 (normal renal) / p.406-407 Eq.14.3 (CrCl<10).
    Use when albumin < 3.5 g/dL or CrCl < 25 mL/min.
    """
    _require_finite(c_measured_mg_l=c_measured_mg_l, albumin_g_dl=albumin_g_dl)
    if c_measured_mg_l <= 0 or albumin_g_dl <= 0:
        raise ValueError("c_measured_mg_l and albumin_g_dl must be positive")
    if severe_renal_impairment:
        c_corrected = c_measured_mg_l / (0.1 * albumin_g_dl + 0.1)
        equation_used = "Eq. 14.3 (CrCl < 10 mL/min) -- Winter p.406-407 / Bauer p.489"
    else:
        c_corrected = c_measured_mg_l / (0.2 * albumin_g_dl + 0.1)
        equation_used = "Eq. 14.2 (CrCl >= 10-25 mL/min) -- Winter p.406 / Bauer p.489"
    return {"c_corrected_mg_l": round(c_corrected, 2), "equation_used": equation_used}
