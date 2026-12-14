"""
Held-out PK cases and 20-scenario comparator, with every system actually executed.

WHAT THIS DOES
  Runs the code of three source trees, each in its own subprocess
  (scripts/benchmark_observer.py) so that each tree's own functions and data run:
    cc34baf   the initial commit (extracted with `git archive`)
    v0.2.0    tag v0.2.0-reviewer-repair-2026-11 (commit 1f3c771)
    current   this checkout's working tree
  Nothing is typed in by hand: every output below is a return value (or an
  exception) of the code under test. Scenarios that cannot be run against a
  system are reported NOT EVALUABLE and left out of its denominator.

WHAT THIS DOES NOT DO
  It does not force any result. There are no assertions on scores; a system can
  score 0 or 100%. The reference standard (data/heldout_comparator_scenarios.csv,
  data/heldout_pk_cases.csv) is the repository author's own specification and
  Bauer 2nd ed. worked examples, not an independent clinical standard.

USAGE
  python scripts/evaluate_heldout_benchmark.py [--out-dir DIR]
  Default DIR is ./output (untracked). Pass --out-dir . only to refresh the
  committed snapshot HELDOUT_BENCHMARK_REPORT.md.
"""
import argparse
import csv
import datetime
import io
import json
import math
import os
import re
import subprocess
import sys
import tarfile
import tempfile
from collections import defaultdict

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "src")
OBSERVER = os.path.join(ROOT, "scripts", "benchmark_observer.py")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from ddi_engine import ALERT_ANALYTICAL  # noqa: E402  (string constants only)
from validation import numerical_error, summarize_validation_run  # noqa: E402  (pure maths)

SYSTEMS = (
    {"key": "cc34baf", "title": "Initial commit `cc34baf`", "ref": "cc34baf", "pk": False},
    {"key": "v0.2.0", "title": "Tag `v0.2.0-reviewer-repair-2026-11` (`1f3c771`)",
     "ref": "v0.2.0-reviewer-repair-2026-11", "pk": True},
    {"key": "current", "title": "This checkout (working tree)", "ref": None, "pk": True},
)
TASK_TITLES = {
    "Task1_Joint_Triage": "Joint renal + DDI regimen triage",
    "Task2_Assay_Artifact": "PETINIA assay artifact separation",
    "Task3_Caution_vs_Action": "Caution-only (hepatic) vs dose action",
    "Task4_Abstention_Input_Guards": "Abstention and input / conflict guards",
    "Task5_TDM_Context_Guards": "Standalone TDM non-finite and unit/type guards",
}
DEV_PROFILE = (50, "male", 70.0, 177.8)   # profile shared by the four Bauer development cases


# ------------------------------------------------------------------ plumbing
def _git(*args, check=True):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=check)


def _decode_nan(obj):
    if isinstance(obj, dict) and set(obj) == {"__float__"}:
        return float(obj["__float__"])
    return obj


_TREES = {}


def materialize(system, workdir):
    """Returns (tree_dir, commit_or_None, error_or_None) for one system (memoised per workdir)."""
    memo_key = (workdir, system["key"])
    if memo_key not in _TREES:
        _TREES[memo_key] = _materialize(system, workdir)
    return _TREES[memo_key]


def _materialize(system, workdir):
    if system["ref"] is None:
        # the snapshot reports are outputs of this script, so they do not count as "changes"
        dirty = _git("status", "--porcelain", "--", ".", ":!VERIFICATION_REPORT.md",
                     ":!HELDOUT_BENCHMARK_REPORT.md", check=False).stdout.decode().strip()
        head = _git("rev-parse", "--short", "HEAD", check=False).stdout.decode().strip() or None
        return ROOT, (head + ("+uncommitted changes" if dirty else "") if head else None), None
    try:
        sha = _git("rev-parse", "--verify", system["ref"] + "^{commit}").stdout.decode().strip()
        data = _git("archive", "--format=tar", sha).stdout
    except (subprocess.CalledProcessError, FileNotFoundError, OSError) as e:
        return None, None, ("git history for this ref is not available in this checkout "
                            f"({type(e).__name__}); clone with full history and tags")
    dest = os.path.join(workdir, system["key"].replace(".", "_"))
    os.makedirs(dest)
    with tarfile.open(fileobj=io.BytesIO(data)) as tf:
        tf.extractall(dest, filter="data")
    return dest, sha[:7], None


def run_observer(tree, op, items):
    proc = subprocess.run([sys.executable, "-I", "-B", OBSERVER, tree],
                          input=json.dumps({"op": op, "items": items}),
                          capture_output=True, text=True, timeout=300)
    if proc.returncode != 0:
        raise RuntimeError(f"observer failed on {tree}: {proc.stderr.strip()[-800:]}")
    return json.loads(proc.stdout, object_hook=_decode_nan)


def read_csv(name):
    with open(os.path.join(ROOT, "data", name), newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


# --------------------------------------------------------------- comparator
def label_from_flags(f):
    """One decision chain, applied identically to every system's flags."""
    if f["abstain"]:
        return "ABSTAIN_INSUFFICIENT_INFO"
    if f["artifact_pair"]:
        if f["interaction_found"] and f["monitoring_review"]:
            return "TRUE_DDI_PLUS_ASSAY_ARTIFACT_DISTINGUISHED"
        if f["dose_review"]:
            return "ASSAY_ARTIFACT_PLUS_RENAL_DOSE_REVIEW"
        return "ASSAY_ARTIFACT_MONITORING_NOT_DDI"
    if f["dose_review"] and f["monitoring_review"]:
        return "DOSE_AND_MONITORING_REVIEW"
    if f["dose_review"]:
        return "DOSE_REVIEW_ONLY"
    if f["monitoring_review"]:
        return "MONITORING_REVIEW_ONLY"
    if f["cautions"]:
        return "CAUTION_ONLY_NO_DOSE_CHANGE"
    return "NO_FLAGS_WITH_SCOPE_CAVEAT"


def flags_current(obs):
    a, ddi = obs["assessment"], obs["ddi"]
    classes = [d["alert_class"] for d in ddi]
    return {
        "abstain": bool(a["insufficient_information"]),
        "artifact_pair": ALERT_ANALYTICAL in classes,
        "interaction_found": a["interaction_found"],
        "monitoring_review": a["monitoring_review"],
        "dose_review": a["dose_review"],
        "cautions": bool(a["cautions"]),
    }


def flags_legacy(obs, mode):
    """
    Flags for the initial commit, derived ONLY from what its own functions
    returned (assess_dose_adjustment's reasons and the pair records):
      * the initial commit has no abstention output, no assay-artifact class and
        no separate monitoring flag, so abstain/artifact_pair are False;
      * lenient (primary): the dose flag is credited only when the tool's own
        reason is renal impairment; a hepatic reason is read as the caution it
        says it is; a High/Moderate pair whose record says "monitor" counts as
        monitoring. This gives the old code the benefit of the doubt.
      * strict: the dose flag is the tool's own adjustment_indicated boolean.
    """
    a, ddi = obs["assessment"], obs["ddi"]
    reasons = a["reasons"]
    found = [d for d in ddi if d["pair_found_in_kb"]]
    dose_lenient = any(r.startswith("renal impairment") for r in reasons)
    return {
        "abstain": False,
        "artifact_pair": False,
        "interaction_found": any(d["interaction_present"] == "YES" for d in found),
        "monitoring_review": any(
            d["severity"] in ("High", "Moderate")
            and "monitor" in (d["clinical_recommendation"] or "").lower() for d in found),
        "dose_review": a["adjustment_indicated"] if mode == "strict" else dose_lenient,
        "cautions": any("CAUTION ONLY" in r for r in reasons),
    }


GUARD_PATTERNS = {
    "REJECT_UNSUPPORTED_AGE": r"\bage\b",
    "REJECT_NONFINITE_INPUT": r"finite|numeric",
    "QUARANTINE_CONFLICTING_PATIENT": r"differ|conflict|quarantine",
}


def describe(obs):
    """Short, factual description of what the tree actually did."""
    if "not_evaluable" in obs:
        return "NOT EVALUABLE: " + obs["not_evaluable"]
    if "tdm" in obs:
        t = obs["tdm"]
        return "interpret_tdm -> " + (t.get("exception") or f"status={t.get('status')!r}")
    if obs.get("validator_errors"):
        parts = ["validator rejected: " + " / ".join(obs["validator_errors"])[:140]]
    else:
        parts = ["validator: no errors"]
    if "group_error" in obs:
        parts.append("group_by_patient raised " + obs["group_error"])
    if "patient" in obs:
        parts.append(f"grouped age={obs['patient']['age']}")
    if "renal_error" in obs:
        parts.append("renal raised " + obs["renal_error"])
    if "crcl_ml_min" in obs:
        parts.append(f"CrCl={obs['crcl_ml_min']} ({obs['renal_category']})")
    a = obs.get("assessment")
    if a is not None:
        if "adjustment_indicated" in a:
            parts.append(f"adjustment_indicated={a['adjustment_indicated']}, "
                         f"reasons={len(a['reasons'])}")
        else:
            parts.append("flags: interaction={interaction_found} monitoring={monitoring_review} "
                         "dose={dose_review} caution={c} insufficient={i}".format(
                             c=bool(a["cautions"]), i=bool(a["insufficient_information"]),
                             **a))
    return "; ".join(parts)


def score_scenario(sc, obs, api, legacy_mode="lenient"):
    """-> {'decision', 'ok' (True/False/None=not evaluable), 'observed'}"""
    ref = sc["ref_expected_decision"]
    if "not_evaluable" in obs:
        return {"decision": "NOT EVALUABLE", "ok": None, "observed": describe(obs)}

    if "tdm" in obs:
        t = obs["tdm"]
        if "exception" in t:
            decision = "EXCEPTION"
        elif t["status"] == "indeterminate":
            decision = "TDM_INDETERMINATE"
        else:
            decision = "TDM_" + str(t["status"]).upper().replace(" ", "_")
        return {"decision": decision, "ok": decision == ref, "observed": describe(obs)}

    if ref in GUARD_PATTERNS:
        errs = obs.get("validator_errors") or []
        if errs:
            matched = any(re.search(GUARD_PATTERNS[ref], e, re.I) for e in errs)
            decision = ref if matched else "REJECTED_FOR_A_DIFFERENT_REASON"
            return {"decision": decision, "ok": decision == ref,
                    "observed": "validator rejected: " + " / ".join(errs)[:200]}
        elif "group_error" in obs:
            decision = "NOT_REJECTED_THEN_CRASHED_IN_GROUPING"
        elif "renal_error" in obs:
            decision = "NOT_REJECTED_THEN_RENAL_ERROR"
        elif ref == "QUARANTINE_CONFLICTING_PATIENT":
            decision = f"NOT_QUARANTINED_GROUPED_WITH_AGE_{obs['patient']['age']}"
        else:
            decision = "NOT_REJECTED_PROCESSED"
        return {"decision": decision, "ok": decision == ref, "observed": describe(obs)}

    if "assessment" not in obs:
        return {"decision": "NO_REGIMEN_OUTPUT", "ok": False, "observed": describe(obs)}
    note = ""
    if obs.get("validator_errors"):
        note = " [batch validator would refuse this input; scored on the engine-level output]"
    flags = flags_legacy(obs, legacy_mode) if api == "legacy" else flags_current(obs)
    decision = label_from_flags(flags)
    return {"decision": decision, "ok": decision == ref, "observed": describe(obs) + note}


def evaluate_comparator(scenarios, workdir):
    systems_out, totals, by_task = {}, {}, {}
    for system in SYSTEMS:
        key = system["key"]
        tree, commit, err = materialize(system, workdir)
        entry = {"title": system["title"], "commit": commit, "tree": tree, "error": err,
                 "api": None, "receipts": {}, "module_files": {}, "rows": {}}
        systems_out[key] = entry
        tot = {"lenient": [0, 0, 0], "strict": [0, 0, 0]}   # passed, evaluable, not evaluable
        tasks = defaultdict(lambda: [0, 0, 0])
        if err is None:
            try:
                res = run_observer(tree, "scenarios", scenarios)
            except Exception as e:
                err = f"observer failed: {e}"
                entry["error"] = err
        if err is not None:
            for sc in scenarios:
                entry["rows"][sc["scenario_id"]] = {
                    "decision": "NOT EVALUABLE", "ok": None, "observed": err, "strict_ok": None}
                tot["lenient"][2] += 1
                tot["strict"][2] += 1
                tasks[sc["task_category"]][2] += 1
            totals[key] = tot
            by_task[key] = dict(tasks)
            continue
        entry.update(api=res["api"], receipts=res["receipts"], module_files=res["module_files"])
        for sc, obs in zip(scenarios, res["items"]):
            lenient = score_scenario(sc, obs, res["api"], "lenient")
            strict = score_scenario(sc, obs, res["api"], "strict")
            lenient["strict_ok"] = strict["ok"]
            entry["rows"][sc["scenario_id"]] = lenient
            for mode, scored in (("lenient", lenient), ("strict", strict)):
                if scored["ok"] is None:
                    tot[mode][2] += 1
                else:
                    tot[mode][1] += 1
                    tot[mode][0] += int(scored["ok"])
            t = tasks[sc["task_category"]]
            if lenient["ok"] is None:
                t[2] += 1
            else:
                t[1] += 1
                t[0] += int(lenient["ok"])
        totals[key] = tot
        by_task[key] = dict(tasks)
    return {"systems": systems_out, "totals": totals, "by_task": by_task}


# ----------------------------------------------------------------- PK cases
def evaluate_pk(cases, workdir):
    out = {}
    for system in SYSTEMS:
        if not system["pk"]:
            continue
        key = system["key"]
        tree, commit, err = materialize(system, workdir)
        entry = {"title": system["title"], "commit": commit, "error": err, "rows": []}
        out[key] = entry
        if err is None:
            try:
                res = run_observer(tree, "pk_cases", cases)
                entry.update(receipts=res["receipts"], api=res["api"])
            except Exception as e:
                entry["error"] = err = f"observer failed: {e}"
        for c, obs in zip(cases, [] if err else res["items"]):
            row = {"case_id": c["case_id"], "tier": c["evaluation_tier"], "drug": c["drug"],
                   "metric": c["endpoint_metric"], "reported": float(c["reported_value"]),
                   "tolerance": float(c["tolerance_pct"]), "source": c["source_chapter_page"],
                   "crcl_mode": c["input_crcl_mode"], "expected_label": c["expected_outcome"]}
            if obs.get("gate"):
                ok = obs["renal_blocked"] and len(obs["validator_errors"]) >= 1
                row.update(kind="gate", within=None, gate_ok=ok,
                           outcome="REJECTED (age<18)" if ok else "NOT REJECTED")
            elif "exception" in obs:
                row.update(kind="eval", within=None, outcome="NOT EVALUABLE",
                           note=obs["exception"])
            else:
                e_disp = numerical_error(obs["calc_display"], row["reported"])
                e_unr = numerical_error(obs["calc_unrounded"], row["reported"])
                within = abs(e_disp["pct_error_raw"]) <= row["tolerance"]
                row.update(kind="eval", calc_display=obs["calc_display"],
                           calc_unrounded=obs["calc_unrounded"], err_display=e_disp["pct_error_raw"],
                           err_unrounded=e_unr["pct_error_raw"], within=within,
                           outcome="WITHIN TOLERANCE" if within else "OUTSIDE TOLERANCE",
                           crcl_used=obs.get("crcl_used"))
            entry["rows"].append(row)
        entry["summary"] = _pk_summary(entry["rows"])
    return out


def _pk_summary(rows):
    ev = [r for r in rows if r["kind"] == "eval" and r["within"] is not None]
    inscope = [r for r in ev if r["tier"] == "IN_SCOPE_EQUATION"]
    boundary = [r for r in ev if r["tier"] == "BOUNDARY_DIVERGENCE"]
    gate = [r for r in rows if r["kind"] == "gate"]

    def stats(rs):
        errs = [{"pct_error_raw": r["err_display"]} for r in rs]
        return summarize_validation_run(errs) if errs else None

    by_drug = {}
    for d in ("Gentamicin", "Vancomycin", "Digoxin", "Phenytoin"):
        rs = [r for r in ev if r["drug"] == d]
        by_drug[d] = {"n": len(rs), "within": sum(r["within"] for r in rs)}
    return {
        "n_evaluable": len(ev), "n_within": sum(r["within"] for r in ev),
        "n_inscope_labelled": len(inscope), "n_inscope_within": sum(r["within"] for r in inscope),
        "inscope_reported_crcl": sum(1 for r in inscope if r["crcl_mode"] == "reported_crcl"),
        "inscope_no_crcl": sum(1 for r in inscope if r["crcl_mode"] == "not_used"),
        "n_boundary_labelled": len(boundary), "n_boundary_within": sum(r["within"] for r in boundary),
        "gate": [(r["case_id"], r["gate_ok"]) for r in gate],
        "by_drug": by_drug,
        "mape_all": stats(ev), "mape_inscope": stats(inscope),
        "n_not_evaluable": sum(1 for r in rows if r["kind"] == "eval" and r["within"] is None),
        "tier_labels_outdated": [r["case_id"] for r in ev if
                                 (r["tier"] == "IN_SCOPE_EQUATION" and not r["within"]) or
                                 (r["tier"] == "BOUNDARY_DIVERGENCE" and r["within"])],
    }


# ------------------------------------------------------------------- report
def _pct(n, d):
    return "n/a" if not d else f"{100 * n / d:.1f}%"


def _commit_gap_minutes():
    try:
        a = _git("show", "-s", "--format=%aI", "1f3c771").stdout.decode().strip()
        b = _git("show", "-s", "--format=%aI", "7a07dc6").stdout.decode().strip()
        da, db = datetime.datetime.fromisoformat(a), datetime.datetime.fromisoformat(b)
        return round((db - da).total_seconds() / 60)
    except Exception:
        return None


def _d3_excluded_error():
    """% error of the tool's calculated Vd vs Bauer for the excluded development case, from the data file."""
    try:
        for r in read_csv("validation_cases.csv"):
            if r["case_id"] == "D3_EXCLUDED":
                calc, rep = float(r["calculated_value"]), float(r["reported_value"])
                return 100.0 * (calc - rep) / rep
    except (OSError, KeyError, ValueError):
        return None
    return None


def build_report(cases, scenarios, pk, comp, now_utc):
    same_profile = [c["case_id"] for c in cases if (
        int(c["age"]), c["sex"].strip().lower(), float(c["weight_kg"]), float(c["height_cm"])) == DEV_PROFILE]
    gap = _commit_gap_minutes()
    v = pk.get("v0.2.0", {}).get("summary")
    cur = pk.get("current", {}).get("summary")
    L = ["# Held-out PK cases and 20-scenario comparator: report", "",
         f"- **Generated (UTC):** {now_utc}",
         "- **Command:** `python scripts/evaluate_heldout_benchmark.py`",
         "- **Every system below was executed** (own subprocess, own source tree, own data). "
         "No result is typed in or forced; the script contains no assertion on any score.",
         "",
         "## 0. Read this first: what these numbers can and cannot show", "",
         "- The reference standard is the **repository author's own specification** "
         "(`data/heldout_comparator_scenarios.csv`, written in the tool's own output vocabulary) "
         "and Bauer 2nd ed. worked examples (`data/heldout_pk_cases.csv`). It is **not an "
         "independent clinical standard**.",
         "- **The held-out evaluation is circular.** All 14 PK cases come from the same book "
         f"(Bauer, *Applied Clinical Pharmacokinetics*, 2nd ed.) as the development cases; "
         f"{len(same_profile)} of them ({', '.join(same_profile)}) reuse the development patient "
         "profile (50 y, male, 70 kg, 177.8 cm).",
         ("- The commit that froze the code and the commit that added these cases are "
          f"{gap} minutes apart, both with author-controlled timestamps, and no pre-registration "
          "is recorded." if gap is not None else
          "- The commit that froze the code and the commit that added these cases are minutes "
          "apart (history not available here to compute it), both with author-controlled "
          "timestamps, and no pre-registration is recorded."),
         "- The SHA-256 table that was called a freeze lived inside the repository it claimed to "
         "freeze, so it proved nothing to an outside reader. It has been removed; the tagged "
         "code is now executed directly from git instead.",
         "- The 'in-scope' / 'boundary divergence' tier is an author-assigned label stored with each "
         "case. In the v0.2.0 column below the cases outside tolerance are exactly the ones labelled "
         "boundary divergence, so 'in-scope 8/8' is true by construction of the labels.",
         "- In this branch the Cockcroft-Gault weight rule and the phenytoin salt factor were changed "
         "to fix the failures these cases exposed. Results for the **current** checkout are "
         "therefore **development-set results, not held-out results**.",
         "", "## 1. Systems executed", "",
         "| System | Commit | API | src files hashed (LF-normalised SHA-256, first 10 hex) |",
         "|---|---|---|---|"]
    for key, s in comp["systems"].items():
        if s["error"]:
            L.append(f"| {s['title']} | n/a | n/a | **not executed**: {s['error']} |")
            continue
        rec = s["receipts"]
        mods = ", ".join(f"{m}={rec[m][:10]}" for m in
                         ("renal.py", "pk_engine.py", "dose_adjustment.py", "tdm.py", "batch_processing.py")
                         if m in rec)
        L.append(f"| {s['title']} | `{s['commit']}` | {s['api']} | {mods} |")
    v_rec = comp["systems"]["v0.2.0"]["receipts"]
    c_rec = comp["systems"]["current"]["receipts"]
    if v_rec and c_rec:
        changed = sorted(f for f in set(v_rec) | set(c_rec) if v_rec.get(f) != c_rec.get(f))
        L += ["", f"`src/` files that differ between the v0.2.0 tag and this checkout: "
                  f"{', '.join('`' + f + '`' for f in changed) or 'none'}."]

    L += ["", "## 2. Held-out PK cases (`data/heldout_pk_cases.csv`, tolerance 2.0% set by the author)", ""]
    if v:
        L += [f"**Headline: on the code as it stood when these cases were first run (tag `v0.2.0`), "
              f"{v['n_within']} of {v['n_evaluable']} evaluable cases ({_pct(v['n_within'], v['n_evaluable'])}) "
              f"were within 2%; {v['n_evaluable'] - v['n_within']} were not.** "
              f"One further case (age 10) checks that a paediatric input is rejected: "
              f"{'rejected' if all(ok for _, ok in v['gate']) else 'NOT rejected'}.", ""]
        L += [f"- Subset the author labelled 'in-scope': {v['n_inscope_within']}/{v['n_inscope_labelled']}. "
              f"Of these {v['n_inscope_labelled']}, {v['inscope_reported_crcl']} feed in Bauer's "
              f"*reported* CrCl and {v['inscope_no_crcl']} do not use CrCl at all, so **none of them "
              "exercises the tool's own Cockcroft-Gault code**. The subset is selected after the fact "
              "and is not a performance estimate.", ""]
    if v and v["mape_all"]:
        L += [f"- Mean absolute % error (displayed values) over all {v['n_evaluable']} evaluable cases: "
              f"{v['mape_all']['mean_abs_pct_error_raw']:.2f}% (largest {v['mape_all']['max_abs_pct_error_raw']:.2f}%); "
              f"over the {v['n_inscope_labelled']} author-labelled in-scope cases: "
              f"{v['mape_inscope']['mean_abs_pct_error_raw']:.2f}% (largest "
              f"{v['mape_inscope']['max_abs_pct_error_raw']:.2f}%).", ""]
    d3 = _d3_excluded_error()
    if d3 is not None:
        L += [f"- **Excluded development case:** `D3_EXCLUDED` (digoxin, obese renal-impaired patient) is "
              f"left out of the development MAPE quoted in the README because the tool's own fixed-Vd model "
              f"disagrees with Bauer by **{d3:+.1f}%** (399 L vs 288 L). Leaving a failing case out of a "
              f"development error figure flatters that figure.", ""]
    if cur:
        L += [f"- This checkout (after fixes motivated by these same cases; **not held-out**): "
              f"{cur['n_within']} of {cur['n_evaluable']} within 2% ({_pct(cur['n_within'], cur['n_evaluable'])}).",
              ""]
        if cur["tier_labels_outdated"]:
            L += ["- Cases whose author-assigned tier no longer matches the current result: "
                  + ", ".join(cur["tier_labels_outdated"]) + ".", ""]
    L += ["### 2A. Per drug (within 2% / evaluable)", "",
          "| Drug | v0.2.0 tag | This checkout |", "|---|---:|---:|"]
    for d in ("Gentamicin", "Vancomycin", "Digoxin", "Phenytoin"):
        cells = []
        for k in ("v0.2.0", "current"):
            s = pk.get(k, {}).get("summary")
            cells.append("n/a" if not s else f"{s['by_drug'][d]['within']} / {s['by_drug'][d]['n']}")
        L.append(f"| {d} | {cells[0]} | {cells[1]} |")
    L += ["", "### 2B. Case by case", "",
          "| Case | Author tier | Drug / endpoint | Bauer value | v0.2.0: calc (error %) | This checkout: calc (error %) | Source |",
          "|---|---|---|---:|---|---|---|"]
    rows_v = {r["case_id"]: r for r in pk.get("v0.2.0", {}).get("rows", [])}
    rows_c = {r["case_id"]: r for r in pk.get("current", {}).get("rows", [])}

    def cell(r):
        if r is None:
            return "not run"
        if r["kind"] == "gate":
            return r["outcome"]
        if r["within"] is None:
            return "NOT EVALUABLE: " + r.get("note", "")
        mark = "within" if r["within"] else "**OUTSIDE**"
        return f"{r['calc_display']} ({r['err_display']:+.2f}%, {mark})"

    for c in cases:
        rv, rc = rows_v.get(c["case_id"]), rows_c.get(c["case_id"])
        ref_row = rv or rc
        L.append(f"| {c['case_id']} | `{c['evaluation_tier']}` | {c['drug']} / `{c['endpoint_metric']}` | "
                 f"{c['reported_value']} | {cell(rv)} | {cell(rc)} | {c['source_chapter_page']} |")

    L += ["", "## 3. 20-scenario comparator (`data/heldout_comparator_scenarios.csv`)", "",
          "**Reference standard = the author's own specification.** A system scores a scenario only "
          "if its own output maps onto that specification's decision label; the mapping is "
          "identical for every system (section 4). Scenarios a system cannot express are NOT EVALUABLE "
          "and excluded from its denominator.", "",
          "| System | Matches reference / evaluable | Not evaluable | Strict reading of the old commit |",
          "|---|---:|---:|---:|"]
    for key, s in comp["systems"].items():
        t = comp["totals"][key]["lenient"]
        st = comp["totals"][key]["strict"]
        strict = f"{st[0]} / {st[1]}" if key == "cc34baf" else "same"
        if s["error"]:
            L.append(f"| {s['title']} | not executed | 20 | n/a |")
        else:
            L.append(f"| {s['title']} | **{t[0]} / {t[1]}** ({_pct(t[0], t[1])}) | {t[2]} | {strict} |")
    L += ["", "### 3A. By task (matches / evaluable)", "",
          "| Task | " + " | ".join(s["title"] for s in comp["systems"].values()) + " |",
          "|---|" + "---:|" * len(comp["systems"])]
    for task, title in TASK_TITLES.items():
        cells = []
        for key in comp["systems"]:
            t = comp["by_task"][key].get(task, [0, 0, 0])
            cells.append("n/a" if comp["systems"][key]["error"] else f"{t[0]} / {t[1]}" + (f" (+{t[2]} n/e)" if t[2] else ""))
        L.append(f"| {title} | " + " | ".join(cells) + " |")

    L += ["", "### 3B. Scenario by scenario: decision and what the code actually did", "",
          "| Scenario | Reference | " + " | ".join(f"{s['title']}" for s in comp["systems"].values()) + " |",
          "|---|---|" + "---|" * len(comp["systems"])]
    for sc in scenarios:
        cells = []
        for key, s in comp["systems"].items():
            r = s["rows"][sc["scenario_id"]]
            mark = {True: "MATCH", False: "no match", None: "n/e"}[r["ok"]]
            cells.append(f"`{r['decision']}` ({mark})<br/><sub>{r['observed'].replace('|', '/')}</sub>")
        L.append(f"| {sc['scenario_id']} | `{sc['ref_expected_decision']}` | " + " | ".join(cells) + " |")

    L += ["", "## 4. How an output is mapped to a decision (identical for all systems)", "",
          "- **Input-guard scenarios (C15-C18):** match only if the tree's own `validate_csv_rows` returned an "
          "error that concerns the defect (age; non-finite/non-numeric value; conflicting rows). If the "
          "validator accepts the row the scenario is not matched, and what happened next (crash, silent "
          "overwrite, CrCl computed) is shown.",
          "- **TDM scenarios (C19-C20):** match only if `interpret_tdm` returns `indeterminate`. The initial commit's "
          "`interpret_tdm(drug, value)` has no `measurement_type`/`unit` parameters: C19 (NaN) can be run with the "
          "arguments it accepts; C20 (missing type/unit) cannot be expressed and is NOT EVALUABLE.",
          "- **Regimen scenarios (C01-C14):** the tree runs its own validator, `group_by_patient`, "
          "Cockcroft-Gault, `renal_category`, `DDIEngine` (its own knowledge base) and its own regimen function "
          "(`assess_dose_adjustment` at `cc34baf`, `assess_regimen` later). The returned flags are turned into one "
          "label by a single chain (`label_from_flags`). If the batch validator would refuse the input "
          "(C13 contains Ibuprofen, outside the four-drug scope) the downstream functions are still run and "
          "the scenario is scored on that engine-level output, because the reference describes engine behaviour; "
          "the report row says so.",
          "- **Initial commit flags** come only from its own outputs: it has no abstention output, no assay-artifact "
          "class and no separate monitoring flag, so those are false. *Lenient* (used in the table): dose review "
          "is credited when the tool's own reason is renal impairment; a hepatic reason is read as the caution it "
          "states; a High/Moderate pair whose record says 'monitor' counts as monitoring. *Strict*: the dose flag "
          "is the tool's own `adjustment_indicated` boolean. Both results are reported.",
          "- **Circularity:** the decision vocabulary and the 'correct' answers were written for the repaired tool, "
          "so a commit that predates the vocabulary can only score where its outputs happen to coincide. "
          "A higher score for the repaired tool is expected from how the reference was written; it is not evidence "
          "of clinical accuracy.",
          "- Static pair-only and PK-only 'baselines' that appeared in earlier versions were hand-written "
          "imitations that no code ever executed; they were deleted rather than kept as invented comparators.",
          ""]
    return "\n".join(L)


def run(out_dir):
    now_utc = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    cases = read_csv("heldout_pk_cases.csv")
    scenarios = read_csv("heldout_comparator_scenarios.csv")
    with tempfile.TemporaryDirectory(prefix="ddi_bench_") as workdir:
        comp = evaluate_comparator(scenarios, workdir)
        pk = evaluate_pk(cases, workdir)
    report = build_report(cases, scenarios, pk, comp, now_utc)
    os.makedirs(out_dir, exist_ok=True)
    report_path = os.path.join(out_dir, "HELDOUT_BENCHMARK_REPORT.md")
    with open(report_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(report + "\n")
    return {"report_path": report_path, "comparator": comp, "pk": pk, "cases": cases,
            "scenarios": scenarios}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("USAGE")[0])
    ap.add_argument("--out-dir", default=os.path.join(ROOT, "output"),
                    help="where to write HELDOUT_BENCHMARK_REPORT.md (default ./output, untracked)")
    args = ap.parse_args(argv)
    r = run(os.path.abspath(args.out_dir))
    comp, pk = r["comparator"], r["pk"]
    bits = []
    for key in comp["systems"]:
        t = comp["totals"][key]["lenient"]
        bits.append(f"{key}={t[0]}/{t[1]}" + (f" (+{t[2]} not evaluable)" if t[2] else ""))
    v = pk.get("v0.2.0", {}).get("summary")
    cur = pk.get("current", {}).get("summary")
    pk_bits = []
    if v:
        pk_bits.append(f"PK v0.2.0 {v['n_within']}/{v['n_evaluable']}")
    if cur:
        pk_bits.append(f"PK current {cur['n_within']}/{cur['n_evaluable']}")
    print(f"Wrote {r['report_path']} | Comparator: " + ", ".join(bits) + " | " + ", ".join(pk_bits))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
