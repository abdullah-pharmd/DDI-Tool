"""
Benchmark observer: runs ONE source tree's own code and reports what it did.

This file is executed as a subprocess by scripts/evaluate_heldout_benchmark.py,
once per system under test (the initial commit cc34baf, the v0.2.0 tag, and the
working tree). The tree under test is passed as argv[1]; its ``src/`` is put
first on sys.path and its own ``data/`` is used, so the functions that run are
the functions of THAT commit. Nothing here imitates old behaviour: it calls the
tree's functions and records their return values or exceptions.

The same driver is used for every tree, with one API switch because the
initial commit predates ``assess_regimen``/``summarize`` and the keyword
arguments of ``interpret_tdm``:

  legacy  (cc34baf):  assess_dose_adjustment(...), interpret_tdm(drug, value)
  current (v0.2.0+):  assess_regimen(...),         interpret_tdm(drug, value,
                                                     measurement_type=, unit=)

Protocol: one JSON object on stdin ({"op": ..., "items": [...]}), one JSON
object on stdout. No decision about pass/fail is made here.
"""
import hashlib
import inspect
import json
import math
import os
import sys
import traceback


def _jsonable(x):
    """Makes floats such as NaN/inf and tuples survive JSON."""
    if isinstance(x, float):
        if math.isnan(x):
            return {"__float__": "nan"}
        if math.isinf(x):
            return {"__float__": "inf" if x > 0 else "-inf"}
        return x
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple, set)):
        return [_jsonable(v) for v in x]
    return x


def _err(e):
    return f"{type(e).__name__}: {e}"


def load_tree(tree):
    tree = os.path.abspath(tree)
    src = os.path.join(tree, "src")
    sys.path.insert(0, src)
    os.chdir(tree)
    import batch_processing, ddi_engine, dose_adjustment, pk_engine, renal, tdm  # noqa: E401
    mods = dict(batch_processing=batch_processing, ddi_engine=ddi_engine,
                dose_adjustment=dose_adjustment, pk_engine=pk_engine,
                renal=renal, tdm=tdm)
    legacy = (hasattr(dose_adjustment, "assess_dose_adjustment")
              and not hasattr(dose_adjustment, "assess_regimen"))
    receipts = {}
    for name in sorted(os.listdir(src)):
        if name.endswith(".py"):
            raw = open(os.path.join(src, name), "rb").read().replace(b"\r\n", b"\n")
            receipts[name] = hashlib.sha256(raw).hexdigest()
    return tree, mods, legacy, receipts


def _parse_kv(s):
    out = {}
    for part in (s or "").split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    return out


# ---------------------------------------------------------------- scenarios
def observe_scenario(sc, tree, mods, legacy):
    bp, dd, da, rn, tdm = (mods[k] for k in
                           ("batch_processing", "ddi_engine", "dose_adjustment", "renal", "tdm"))
    obs = {"scenario_id": sc["scenario_id"], "api": "legacy" if legacy else "current"}

    # --- standalone TDM scenarios
    if sc["tdm_drug"].strip():
        raw = sc["tdm_val"].strip()
        val = float("nan") if raw.lower() == "nan" else float(raw)
        mtype = sc["tdm_type"].strip() or None
        unit = sc["tdm_unit"].strip() or None
        params = list(inspect.signature(tdm.interpret_tdm).parameters)
        obs["tdm_params_accepted"] = params
        if "measurement_type" not in params and (mtype is None or unit is None):
            obs["not_evaluable"] = (
                "this scenario tests a missing measurement_type/unit; interpret_tdm of this "
                "commit has no such parameters, so the scenario cannot be expressed")
            return obs
        try:
            if "measurement_type" in params:
                res = tdm.interpret_tdm(sc["tdm_drug"].strip(), val,
                                        measurement_type=mtype, unit=unit)
            else:
                res = tdm.interpret_tdm(sc["tdm_drug"].strip(), val)
            obs["tdm"] = {"status": res.get("status"), "reasons": res.get("reasons")}
            if "measurement_type" not in params:
                obs["tdm"]["note"] = ("measurement_type/unit were not passed (parameters do "
                                      "not exist in this commit); only drug and value were")
        except Exception as e:  # recorded, not hidden
            obs["tdm"] = {"exception": _err(e)}
        return obs

    # --- batch rows exactly as the app's batch tab would receive them
    drugs = [d.strip() for d in sc["drugs"].split(";") if d.strip()]
    rows = []
    for idx, d in enumerate(drugs, start=1):
        age = "60" if (sc["batch_extra_row"] == "conflict_age_60" and idx == 2) else sc["age"]
        rows.append({
            "patient_id": sc["scenario_id"], "age": age, "sex": sc["sex"],
            "weight_kg": sc["weight_kg"], "height_cm": sc["height_cm"],
            "scr_mg_dl": sc["scr_mg_dl"], "hepatic_impairment": sc["hepatic_impairment"],
            "drug": d, "nyha_class": sc["nyha_class"] or "I",
        })
    obs["validator_errors"] = bp.validate_csv_rows(rows)
    # The batch tab stops at validator errors. We still run the downstream
    # functions afterwards ("engine level") and record what they did, so a
    # scenario about engine behaviour (e.g. an out-of-KB pair) is not scored
    # on the validator's scope check alone. The scorer says which it used.
    obs["processed"] = not obs["validator_errors"]

    try:
        patient = bp.group_by_patient(rows)[sc["scenario_id"]]
        obs["patient"] = {k: v for k, v in patient.items() if k != "drugs"}
    except Exception as e:
        obs["group_error"] = _err(e)
        return obs

    try:
        renal = rn.crcl_cockcroft_gault(patient["age"], patient["weight_kg"],
                                        patient["height_cm"], patient["sex"],
                                        patient["scr_mg_dl"])
        cat = rn.renal_category(renal["crcl_ml_min"])
        obs["crcl_ml_min"] = renal["crcl_ml_min"]
        obs["renal_category"] = cat["category"]
    except Exception as e:
        obs["renal_error"] = _err(e)
        return obs

    engine = dd.DDIEngine(os.path.join(tree, "data", "ddi_knowledge_base.csv"))
    findings = engine.check_all_pairs(patient["drugs"]) if len(patient["drugs"]) >= 2 else []
    obs["ddi"] = [{
        "pair": f"{f['drug_a']}+{f['drug_b']}",
        "pair_found_in_kb": f.get("pair_found_in_kb"),
        "alert_class": f.get("alert_class"),
        "severity": f.get("severity"),
        "interaction_present": f.get("interaction_present"),
        "interaction_category": f.get("interaction_category"),
        "clinical_recommendation": f.get("clinical_recommendation"),
    } for f in findings]
    hep = patient["hepatic_impairment"]
    try:
        if legacy:
            a = da.assess_dose_adjustment(cat["category"], findings, tdm_status=None,
                                          hepatic_flag=hep)
        else:
            a = da.assess_regimen(cat["category"], findings, tdm_status=None,
                                  hepatic_flag=hep)
        obs["assessment"] = a
        obs["hepatic_flag_used"] = hep
    except Exception as e:
        obs["assess_error"] = _err(e)
    return obs


# ---------------------------------------------------------------- PK cases
def observe_pk_case(c, tree, mods, legacy):
    bp, rn, pk = mods["batch_processing"], mods["renal"], mods["pk_engine"]
    out = {"case_id": c["case_id"]}
    try:
        age = int(c["age"]); sex = c["sex"].strip().lower()
        wt = float(c["weight_kg"]); ht = float(c["height_cm"]); scr = float(c["scr_mg_dl"])
        mode = c["input_crcl_mode"].strip()
        rep_crcl = float(c["reported_crcl_ml_min"])
        kv = _parse_kv(c["other_inputs"]); metric = c["endpoint_metric"].strip()
        drug = c["drug"]

        if c["evaluation_tier"] == "UNSUPPORTED_POPULATION_GATE":
            blocked = False
            try:
                rn.crcl_cockcroft_gault(age, wt, ht, sex, scr)
            except ValueError:
                blocked = True
            errs = bp.validate_csv_rows([{
                "patient_id": c["case_id"], "age": str(age), "sex": sex,
                "weight_kg": str(wt), "height_cm": str(ht), "scr_mg_dl": str(scr),
                "hepatic_impairment": "No", "drug": drug, "nyha_class": ""}])
            out.update(gate=True, renal_blocked=blocked, validator_errors=errs)
            return out

        if mode == "end_to_end_cg":
            crcl = rn.crcl_cockcroft_gault(age, wt, ht, sex, scr)
            crcl_used = crcl["crcl_ml_min"]
            out["crcl_used"] = crcl_used
            out["cg_weight_basis"] = crcl.get("weight_basis")
        else:
            crcl_used = rep_crcl

        if drug == "Gentamicin":
            kwargs = {}
            if "cpeak_target" in kv:
                kwargs["cpeak_target"] = float(kv["cpeak_target"])
            res = pk.gentamicin_pk(wt, crcl_used, ht, sex, **kwargs)
            ke_unr = 0.00293 * crcl_used + 0.014
            disp = res[metric]
            unr = 0.693 / ke_unr if metric == "half_life_hr" else res[metric]
        elif drug == "Vancomycin":
            kwargs = {}
            if "auc24_target" in kv:
                kwargs["auc24_target"] = float(kv["auc24_target"])
            res = pk.vancomycin_pk(wt, crcl_used, ht, sex, **kwargs)
            disp = res[metric]
            unr = res["half_life_hr_unrounded"] if metric == "half_life_hr" else res[metric]
        elif drug == "Digoxin":
            res = pk.digoxin_pk(wt, crcl_used, kv.get("nyha_class", "I"), ht, sex)
            d = pk.digoxin_maintenance_dose(res["cl_ml_min_unrounded"],
                                            float(kv["css_target"]), float(kv.get("F", 1.0)))
            unr = d["dose_ug_per_tau"]; disp = round(unr, 1)
        elif drug == "Phenytoin":
            if metric == "c_corrected_mg_l":
                alb = float(kv["albumin"]); cm = float(kv["c_measured"])
                sev = kv.get("severe_renal", "False") == "True"
                res = pk.winter_tozer_correction(cm, alb, severe_renal_impairment=sev)
                disp = res["c_corrected_mg_l"]
                unr = cm / ((0.1 * alb + 0.1) if sev else (0.2 * alb + 0.1))
            else:
                css = float(kv.get("css_target", 12.0))
                kwargs = {}
                if "formulation" in inspect.signature(pk.phenytoin_pk).parameters:
                    # the case file states the product explicitly in other_inputs
                    kwargs["formulation"] = ("sodium_salt" if "sodium" in c["other_inputs"]
                                             else "free_acid")
                res = pk.phenytoin_pk(wt, css, ht, sex, **kwargs)
                disp = res[metric]
                if metric == "dose_mg_day":
                    unr = (res["vmax_mg_day"] * css) / (res["km_mg_l"] + css)
                    if kwargs.get("formulation") == "sodium_salt":
                        unr = unr / 0.92
                else:
                    unr = float(res[metric])
                out["formulation_arg"] = kwargs.get("formulation", "(parameter does not exist)")
        else:
            raise ValueError(f"unknown drug {drug}")
        out.update(calc_display=disp, calc_unrounded=unr)
    except Exception as e:
        out["exception"] = _err(e) + " | " + traceback.format_exc().strip().splitlines()[-3].strip()
    return out


def main():
    tree = sys.argv[1]
    req = json.loads(sys.stdin.read())
    tree, mods, legacy, receipts = load_tree(tree)
    result = {"api": "legacy" if legacy else "current", "tree": tree,
              "receipts": receipts,
              "module_files": {k: os.path.relpath(v.__file__, tree).replace("\\", "/")
                               for k, v in mods.items()}}
    if req["op"] == "scenarios":
        result["items"] = [observe_scenario(sc, tree, mods, legacy) for sc in req["items"]]
    elif req["op"] == "pk_cases":
        result["items"] = [observe_pk_case(c, tree, mods, legacy) for c in req["items"]]
    else:
        raise SystemExit(f"unknown op {req['op']}")
    sys.stdout.write(json.dumps(_jsonable(result)))


if __name__ == "__main__":
    main()
