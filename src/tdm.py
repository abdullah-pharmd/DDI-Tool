"""
Module 6 — TDM Interpretation (NOT wired into the UI or batch route in this build)
A single value is interpreted only when its measurement identity, units and
timing are stated explicitly. Missing or non-finite inputs return
"indeterminate" -- never "within range".

Scope notes:
- Vancomycin AUC24 400-600 mg*h/L comes from the 2020 consensus guideline for
  serious MRSA infection (Rybak et al. 2020); it is not a general target.
- Gentamicin: the FDA label states upper limits only (peak, trough); "within
  range" there means "not above the labelled limit", not "therapeutic".
- Digoxin: the range is the label's efficacy/toxicity statement; narrower
  targets may be used in particular indications and are NOT evaluated here.
  Concentrations are only meaningful after distribution (see RANGE_SOURCES).
- Phenytoin: the label highlights unbound (free) concentrations in renal or
  hepatic disease or hypoalbuminaemia; a total level is flagged as limited there.
"""
import math

# measurement key -> (low, high, unit). EVERY number below has a source in
# RANGE_SOURCES (verified against the cited text on 2026-12-15). A bound that
# the source does not state is None, not a guess. Full quotes-by-paraphrase and
# the verification record are in docs/clinical_reference_sources.md.
THERAPEUTIC_RANGES = {
    "gentamicin": {
        # FDA label: avoid prolonged peaks above 12 mcg/mL (= mg/L). The label
        # gives no lower peak bound, so none is applied.
        "peak": (None, 12.0, "mg/L"),
        # FDA label: avoid trough levels above 2 mcg/mL. No lower bound stated.
        "trough": (None, 2.0, "mg/L"),
    },
    "vancomycin": {
        "auc24": (400.0, 600.0, "mg*h/L"),       # serious MRSA infection only
    },
    "phenytoin": {
        "total_steady_state": (10.0, 20.0, "mg/L"),
        "free_steady_state": (1.0, 2.0, "mg/L"),
    },
    "digoxin": {
        # FDA label: levels below 0.5 ng/mL associated with diminished efficacy,
        # above 2 ng/mL with increased toxicity without increased benefit.
        "post_distribution": (0.5, 2.0, "ng/mL"),  # timing: see limitations
    },
}

RANGE_SOURCES = {
    ("gentamicin", "peak"): (
        "FDA-approved labeling, Gentamicin Sulfate Injection (Hospira), DailyMed "
        "set ID 977180b3-a222-4282-d485-4a3217674305, accessed 2026-12-15: dosage "
        "should be adjusted so prolonged peak levels above 12 mcg/mL are avoided. "
        "Upper limit only; no lower peak bound is cited."),
    ("gentamicin", "trough"): (
        "Same label and access date: trough levels above 2 mcg/mL are to be "
        "avoided. Upper limit only."),
    ("vancomycin", "auc24"): (
        "Rybak MJ et al. ASHP/IDSA/PIDS/SIDP vancomycin consensus guideline, Am J "
        "Health-Syst Pharm 2020;77(11):835-864 (PMID 32191793); target AUC 400-600 "
        "mg*h/L suggested for invasive MRSA infection (text confirmed in the "
        "executive summary, J Pediatric Infect Dis Soc 2020;9(3):281-284, PMC7358040)."),
    ("phenytoin", "total_steady_state"): (
        "FDA-approved labeling, Dilantin capsules (Viatris), DailyMed set ID "
        "86dd27d1-9cee-48ae-b55d-e2d2f7dbc593, accessed 2026-12-15: effective "
        "total serum concentration 10 to 20 mcg/mL."),
    ("phenytoin", "free_steady_state"): (
        "Same label and access date: unbound phenytoin concentration 1 to 2 mcg/mL."),
    ("digoxin", "post_distribution"): (
        "FDA-approved labeling, Digoxin Tablets (ANI), DailyMed set ID "
        "dba3b3f7-3ff2-4996-8653-b0e54a398bf9, accessed 2026-12-15: levels below "
        "0.5 ng/mL associated with diminished efficacy; levels above 2 ng/mL with "
        "increased toxicity without increased benefit."),
}

INDETERMINATE = "indeterminate"


def interpret_tdm(drug: str, measured_value, measurement_type: str = None,
                  unit: str = None, context: dict = None) -> dict:
    """
    Compares one measured level to a sourced range for an explicitly named
    measurement. Returns a qualitative flag only — it never recalculates a dose.
    context (optional): {"albumin_g_dl": float, "renal_or_hepatic_disease": bool}
    """
    drug_key = (drug or "").strip().lower()
    if drug_key not in THERAPEUTIC_RANGES:
        raise ValueError(f"TDM not defined for '{drug}' in this project's scope")
    context = context or {}
    ranges = THERAPEUTIC_RANGES[drug_key]
    result = {"drug": drug, "measured_value": measured_value,
              "measurement_type": measurement_type, "unit": unit,
              "limitations": [],
              "note": "Qualitative flag only — a clinician determines any dose change."}

    missing = []
    if measurement_type not in ranges:
        missing.append(f"measurement_type must be one of {sorted(ranges)}")
    if not _is_finite_number(measured_value):
        missing.append("measured_value must be a finite number")
    if missing:
        result.update(status=INDETERMINATE, reasons=missing)
        return result

    low, high, expected_unit = ranges[measurement_type]
    if unit != expected_unit:
        result.update(status=INDETERMINATE,
                      reasons=[f"unit must be stated as '{expected_unit}' (got {unit!r})"])
        return result
    value = float(measured_value)
    if value < 0:
        result.update(status=INDETERMINATE, reasons=["measured_value cannot be negative"])
        return result

    result["source"] = RANGE_SOURCES[(drug_key, measurement_type)]
    if drug_key == "vancomycin":
        result["limitations"].append("AUC24 400-600 target applies to serious MRSA infection")
    if drug_key == "gentamicin":
        result["limitations"].append(
            "label states an upper limit only; 'within range' means not above the "
            "labelled limit, not that the level is therapeutic")
    if drug_key == "digoxin":
        result["limitations"].append(
            "range is the label's efficacy/toxicity association; a narrower target "
            "may apply to a specific indication and is not evaluated; interpret only "
            "after distribution is complete")
    if drug_key == "phenytoin" and measurement_type == "total_steady_state":
        alb = context.get("albumin_g_dl")
        if context.get("renal_or_hepatic_disease") or (alb is not None and alb < 3.5):
            result["limitations"].append(
                "total level is unreliable here; measure unbound phenytoin")

    if low is not None and value < low:
        status = "below range"
    elif value > high:
        status = "above range"
    else:
        status = "within range"
    result.update(status=status, range=(low, high, expected_unit), reasons=[])
    return result


def _is_finite_number(x) -> bool:
    if isinstance(x, bool):
        return False
    try:
        return math.isfinite(float(x))
    except (TypeError, ValueError):
        return False
