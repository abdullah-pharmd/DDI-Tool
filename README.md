# DDI-Tool (ddi-pk-assistant)

[![pytest](https://github.com/abdullah-pharmd/DDI-Tool/actions/workflows/pytest.yml/badge.svg)](https://github.com/abdullah-pharmd/DDI-Tool/actions/workflows/pytest.yml) [![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey.svg)](LICENSE) [![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25153003.svg)](https://doi.org/10.5281/zenodo.25153003)

An educational four-drug pharmacokinetic calculator and drug-drug interaction lookup built in Python and Streamlit. It is a single-author research prototype. It is not endorsed by any hospital, university or regulator, and it must not be used for patient care.

> **Status & Clinical Disclaimer:** Unsubmitted research-in-progress educational software prototype. It is **not clinically validated**, not approved as a medical device, and not valid for acute kidney injury (unstable serum creatinine), dialysis/CRRT, or patients under 18 years. No patient records exist in this repository. Independent clinical adjudication and external unseen-case evaluation have **not** been done. The six drug-interaction severities are the author's own grades and are shown in the app as `PENDING pharmacist review`.

### What this build actually does (Entry-Point Capabilities)

| Entry Point | Modules Invoked | Outputs Produced | Explicitly Not Assessed / Excluded |
|---|---|---|---|
| **Single Patient Workstation** (`app.py` Tab 1) | `renal.py`, `pk_engine.py`, `ddi_engine.py`, `dose_adjustment.py` | Adult Cockcroft-Gault CrCl & FDA renal category; drug-specific PK (`Gentamicin`, `Vancomycin`, `Digoxin` + maintenance dose, `Phenytoin`); 6-pair DDI lookup cards; independent `assess_regimen` / `summarize` flags | Live TDM (`tdm_status=None`), AKI/dialysis, patients < 18 yr, automatic interval extension, renal-based DDI alert escalation |
| **PDF Summary** (`src/report_generator.py`) | Formats single-patient dicts via `summarize()` and `ALERT_LABELS` | Timestamped educational/research PDF matching single-patient flags and cards, including each pair's reviewer sign-off status | Does not recalculate inputs or run TDM |
| **Batch Cohort Screening** (`app.py` Tab 2 / `src/batch_processing.py`) | `validate_csv_rows`, `group_by_patient`, `screen_patient` (`renal.py`, `ddi_engine.py`, `dose_adjustment.py`) | Per-patient renal category, 6-pair DDI flags, and `summarize()` status after strict pre-grouping validation | Drug-specific PK calculations (`pk_engine.py`) and TDM (both listed under `Not assessed` in every batch row) |
| **TDM Helper** (`src/tdm.py`) | Standalone `interpret_tdm()` | Qualitative flag (`below range`, `within range`, `above range`, or `indeterminate`) against ranges that each carry a source (see `docs/clinical_reference_sources.md`) | Not wired into UI or batch workflow in this build |
| **ML Audit Illustration** (`src/ddi_ml.py`, `src/explainability.py`) | Standalone `train_audit_model()` | Illustrative training-set fit on the 6-row lookup table | Does NOT provide independent evidence of predictive performance |

### Key Architectural Boundaries
- **No default dose targets.** The gentamicin target peak, vancomycin target AUC24, digoxin target Css and phenytoin target Css are blank inputs the user must fill in; no number is pre-filled. Phenytoin additionally requires choosing the product (free acid, `S = 1.0`, or sodium salt, `S = 0.92`): both doses are shown side by side, because the choice changes the dose by about 8% (Bauer 2nd ed. Ch.10 pp.503-505; Dilantin labeling section 2.4).
- **Cockcroft-Gault weight rule.** Actual body weight is used up to 1.3 x IBW; adjusted body weight only above 1.3 x IBW. Bauer's own worked examples (CrCl 115 and 44 mL/min) reproduce with actual weight, not IBW. The Salazar-Corcoran equation Bauer uses for obese patients is **not** implemented.
- **Independent Renal & DDI Flags:** `DDIEngine` (`src/ddi_engine.py`) takes `(drug_a, drug_b)` only and does not read renal function. `assess_regimen` (`src/dose_adjustment.py`) displays renal `dose_review`, DDI `interaction_found` / `monitoring_review`, `cautions` (hepatic flag is caution-only, never a calculated dose change), `insufficient_information`, and `not_assessed` side by side without escalating pair severity or extending dosing intervals automatically.
- **Structured Alert Classification:** UI cards and PDF exports map directly from `alert_class` (`ALERT_HIGH`, `ALERT_MODERATE`, `ALERT_ANALYTICAL`, `ALERT_NEGATIVE_SEARCH`, `ALERT_NOT_IN_KB`), keeping the `Vancomycin + Digoxin` PETINIA immunoassay artifact (`Tang et al. 2022, PMID 35541501`) separate from pharmacologic interactions and distinguishing documented negative searches from unassessed pairs.
- **Input & Dimensional Guards:** Non-finite (`NaN`, `inf`), boolean, and paediatric (`age < 18`) inputs are rejected before grouping or calculation. `phenytoin_pk` validates finite concentrations within a tool-scope total-concentration window (`5.0-25.0 mg/L`) rather than comparing concentration (`mg/L`) to `Vmax` (`mg/day`). Runtime safety checks are ordinary conditionals, not `assert`, so they still run under `python -O`.

### What the evaluation does and does not show

**The 20-scenario reference standard is the author's own specification, not an independent clinical standard.**

- **Development cases (`data/validation_cases.csv`):** 4 included Bauer 2nd ed. adult male cases (`V1`, `V2`, `D1`, `D2`), MAPE `0.35%` and MaxAPE `0.57%` on displayed endpoints (`0.34%` / `0.55%` on full-precision floats). `V2` exposed a nonrenal-clearance weight-scaling defect during development and is kept as a regression check. **A fifth development case, `D3_EXCLUDED` (digoxin, obese renal-impaired patient), is left out of that MAPE: the tool's own fixed-Vd model gives 399 L against Bauer's 288 L (+38.5%).** Bauer's 288 L is exact under the Jusko-Koup renal-dysfunction volume equation, which this tool does not implement.
- **The held-out evaluation is circular and should not be read as validation.** All 14 held-out PK cases come from the same textbook as the development cases, 5 of them reuse the development patient (50 y, male, 70 kg, 177.8 cm), and the code-freeze commit and the commit that added the cases are 22 minutes apart with author-controlled timestamps. No pre-registration is recorded. The SHA-256 table that was once described as a "freeze" lived inside the repository it claimed to freeze, so it proved nothing to an outside reader; it has been removed and the tagged code is now executed directly from git.
- **Headline (14 held-out Bauer cases, `data/heldout_pk_cases.csv`):** on the code as tagged `v0.2.0-reviewer-repair-2026-11`, **8 of 13 evaluable cases (61.5%) were within the author's 2% tolerance**; 5 were not. A fourteenth case (age 10) checks that a paediatric input is rejected, and it is. Mean absolute error over the 13 is 5.19% (largest 20.78%).
  - *Labelled subset, not a performance estimate:* the 8 cases the author labelled "in-scope" are 8/8 within tolerance (MAPE 0.60%). Of those 8, **6 take Bauer's own reported CrCl as an input and 2 do not use CrCl at all, so none of them exercises this tool's Cockcroft-Gault code.** The labels were assigned by the author, and the 5 cases outside tolerance are exactly the 5 labelled "boundary divergence", so 8/8 is true by construction.
  - *After fixes, not held-out:* in this branch the Cockcroft-Gault weight rule and the phenytoin salt factor were changed to fix the failures these cases exposed. The same 13 cases now give 11/13 within 2% (`H_G3_E2E` +9.00% to -1.50%, `H_G4_E2E` +15.21% to +0.21%, `H_P1_SALT` -7.99% to 0.00%; `H_V4_OBESE` stays at +9.71% because Salazar-Corcoran is not implemented; `H_P3_WT_25C` stays at +20.78%). Those cases were used to fix the code, so this is development-set performance.
- **20-scenario comparator (`data/heldout_comparator_scenarios.csv`):** every system below is *run*, from its own source tree, in its own process; nothing is typed in. The reference answers and the decision vocabulary were written for the repaired tool, so a high score for it is expected from how the reference was written and says nothing about clinical accuracy.

  | System (executed) | Matches author's reference | Not evaluable |
  |---|---:|---:|
  | Initial commit `cc34baf` | 9 of 19 (47.4%); 6 of 19 under the strict reading described in the report | 1 (C20: its `interpret_tdm` has no type/unit parameters, so the scenario cannot be expressed) |
  | Tag `v0.2.0-reviewer-repair-2026-11` | 20 of 20 | 0 |
  | This checkout | 20 of 20 | 0 |

  Earlier versions of this README also quoted a "static pair-only checker" and a "single-drug PK-only calculator". Those were hand-written imitations that no code ever executed, and they have been deleted.
- Full tables, per-scenario outputs and how each output is mapped to a decision: `HELDOUT_BENCHMARK_REPORT.md` (a committed snapshot; re-run the script to regenerate). `docs/final_audit.md` holds the audit notes.
- **Adjudicated synthetic consistency matrix (`data/adjudicated_synthetic_cases.csv`):** 16 synthetic cases checking that single-patient logic, PDF output and batch CSV screening agree. This tests internal consistency, not clinical correctness.

### Reproducible Setup & Verification

**Python 3.12 is required for the commands below** (it is the version used by CI and by the author; other versions are untested). Use a **full `git clone`** (with tags): the benchmark extracts commit `cc34baf` and tag `v0.2.0-reviewer-repair-2026-11` from git history. In a source archive without `.git` (for example a Zenodo zip) those columns are reported `NOT EVALUABLE` instead of being guessed.

Linux / macOS (bash):

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

Windows (PowerShell):

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
```

Then, in either shell:

```bash
pip install -r requirements.txt
pytest -v
python scripts/verify_release.py
python scripts/evaluate_heldout_benchmark.py
streamlit run app.py
```

Both scripts write their reports to an untracked `output/` directory by default, so running them leaves the working tree clean. To refresh the committed snapshots (`VERIFICATION_REPORT.md`, `HELDOUT_BENCHMARK_REPORT.md`) deliberately, pass `--out-dir .`. `scripts/verify_release.py` exits non-zero if the test suite or any cross-path consistency check fails. The benchmark script makes no assertion about any score: it reports whatever the code does.

### Authorship, Roles & AI Assistance
- **Author:** Muhammad Abdullah Khan (Department of Pharmaceutics, Faculty of Pharmaceutical Sciences, Government College University Faisalabad, Pakistan) - conceived the prototype, implemented the modules, curated primary citations, audited defects, and prepared the verification suite and manuscript. The affiliation identifies where the author works; it does not mean the institution endorses or has reviewed this software.
- **Independent Verification Status:** Unit tests and synthetic consistency checks pass locally; independent clinical pharmacist adjudication of the 6-pair table (`reviewer_signoff = PENDING pharmacist review`) and external evaluation on unseen clinical cases remain open.
- **Reference sources for clinical numbers:** `docs/clinical_reference_sources.md` lists the label or paper behind each therapeutic range and the numbers that could not be sourced and were therefore removed as defaults.
- **AI Assistance:** AI coding/editing tools were used to assist code refactoring, test generation, and manuscript structural cleanup under author review and verification of all equations, primary PubMed records, and executed test outputs.
