# Held-out PK cases and 20-scenario comparator: report

- **Generated (UTC):** 2026-12-14 22:00:26 UTC
- **Command:** `python scripts/evaluate_heldout_benchmark.py`
- **Every system below was executed** (own subprocess, own source tree, own data). No result is typed in or forced; the script contains no assertion on any score.

## 0. Read this first: what these numbers can and cannot show

- The reference standard is the **repository author's own specification** (`data/heldout_comparator_scenarios.csv`, written in the tool's own output vocabulary) and Bauer 2nd ed. worked examples (`data/heldout_pk_cases.csv`). It is **not an independent clinical standard**.
- **The held-out evaluation is circular.** All 14 PK cases come from the same book (Bauer, *Applied Clinical Pharmacokinetics*, 2nd ed.) as the development cases; 5 of them (H_G1, H_G2, H_D4, H_P2_WT_RENAL, H_P3_WT_25C) reuse the development patient profile (50 y, male, 70 kg, 177.8 cm).
- The commit that froze the code and the commit that added these cases are 22 minutes apart, both with author-controlled timestamps, and no pre-registration is recorded.
- The SHA-256 table that was called a freeze lived inside the repository it claimed to freeze, so it proved nothing to an outside reader. It has been removed; the tagged code is now executed directly from git instead.
- The 'in-scope' / 'boundary divergence' tier is an author-assigned label stored with each case. In the v0.2.0 column below the cases outside tolerance are exactly the ones labelled boundary divergence, so 'in-scope 8/8' is true by construction of the labels.
- In this branch the Cockcroft-Gault weight rule and the phenytoin salt factor were changed to fix the failures these cases exposed. Results for the **current** checkout are therefore **development-set results, not held-out results**.

## 1. Systems executed

| System | Commit | API | src files hashed (LF-normalised SHA-256, first 10 hex) |
|---|---|---|---|
| Initial commit `cc34baf` | `cc34baf` | legacy | renal.py=717694504c, pk_engine.py=79210c5622, dose_adjustment.py=62d169f221, tdm.py=8d8d0aac47, batch_processing.py=85a7c0d296 |
| Tag `v0.2.0-reviewer-repair-2026-11` (`1f3c771`) | `1f3c771` | current | renal.py=402cd778d8, pk_engine.py=4d96d2dca7, dose_adjustment.py=5313ff4af1, tdm.py=2a58658778, batch_processing.py=2646ddef45 |
| This checkout (working tree) | `a63fada` | current | renal.py=29bd1f6b4a, pk_engine.py=fb9d43ff1e, dose_adjustment.py=5313ff4af1, tdm.py=78f93b12d0, batch_processing.py=2646ddef45 |

`src/` files that differ between the v0.2.0 tag and this checkout: `pk_engine.py`, `renal.py`, `report_generator.py`, `tdm.py`.

## 2. Held-out PK cases (`data/heldout_pk_cases.csv`, tolerance 2.0% set by the author)

**Headline: on the code as it stood when these cases were first run (tag `v0.2.0`), 8 of 13 evaluable cases (61.5%) were within 2%; 5 were not.** One further case (age 10) checks that a paediatric input is rejected: rejected.

- Subset the author labelled 'in-scope': 8/8. Of these 8, 6 feed in Bauer's *reported* CrCl and 2 do not use CrCl at all, so **none of them exercises the tool's own Cockcroft-Gault code**. The subset is selected after the fact and is not a performance estimate.

- Mean absolute % error (displayed values) over all 13 evaluable cases: 5.19% (largest 20.78%); over the 8 author-labelled in-scope cases: 0.60% (largest 1.50%).

- **Excluded development case:** `D3_EXCLUDED` (digoxin, obese renal-impaired patient) is left out of the development MAPE quoted in the README because the tool's own fixed-Vd model disagrees with Bauer by **+38.5%** (399 L vs 288 L). Leaving a failing case out of a development error figure flatters that figure.

- This checkout (after fixes motivated by these same cases; **not held-out**): 11 of 13 within 2% (84.6%).

- Cases whose author-assigned tier no longer matches the current result: H_G3_E2E_CRCL, H_G4_E2E_CRCL, H_P1_SALT.

### 2A. Per drug (within 2% / evaluable)

| Drug | v0.2.0 tag | This checkout |
|---|---:|---:|
| Gentamicin | 4 / 6 | 6 / 6 |
| Vancomycin | 1 / 2 | 1 / 2 |
| Digoxin | 1 / 1 | 1 / 1 |
| Phenytoin | 2 / 4 | 3 / 4 |

### 2B. Case by case

| Case | Author tier | Drug / endpoint | Bauer value | v0.2.0: calc (error %) | This checkout: calc (error %) | Source |
|---|---|---|---:|---|---|---|
| H_G1 | `IN_SCOPE_EQUATION` | Gentamicin / `half_life_hr` | 2.3 | 2.32 (+0.87%, within) | 2.32 (+0.87%, within) | Bauer 2nd ed. Ch.4 Ex.1 pp.113-116 & Linear Ex.1 pp.134-135 |
| H_G2 | `IN_SCOPE_EQUATION` | Gentamicin / `half_life_hr` | 8.0 | 7.94 (-0.75%, within) | 7.94 (-0.75%, within) | Bauer 2nd ed. Ch.4 Ex.2 pp.116-117 |
| H_G3_PK | `IN_SCOPE_EQUATION` | Gentamicin / `half_life_hr` | 2.0 | 1.97 (-1.50%, within) | 1.97 (-1.50%, within) | Bauer 2nd ed. Ch.4 Ex.4 pp.119-120 |
| H_G4_PK | `IN_SCOPE_EQUATION` | Gentamicin / `half_life_hr` | 4.8 | 4.85 (+1.04%, within) | 4.85 (+1.04%, within) | Bauer 2nd ed. Ch.4 Ex.5 p.120 |
| H_V3 | `IN_SCOPE_EQUATION` | Vancomycin / `half_life_hr` | 13.6 | 13.62 (+0.15%, within) | 13.62 (+0.15%, within) | Bauer 2nd ed. Ch.5 Trough-Method Ex.1 pp.235-236 |
| H_D4 | `IN_SCOPE_EQUATION` | Digoxin / `maintenance_dose_ug_day` | 125.0 | 125.4 (+0.32%, within) | 125.4 (+0.32%, within) | Bauer 2nd ed. Ch.6 Ex.2 pp.315-316 |
| H_P1_MM | `IN_SCOPE_EQUATION` | Phenytoin / `vmax_mg_day` | 525.0 | 525.0 (+0.00%, within) | 525.0 (+0.00%, within) | Bauer 2nd ed. Ch.10 Ex.1 & Ex.3 pp.503-505 |
| H_P2_WT_RENAL | `IN_SCOPE_EQUATION` | Phenytoin / `c_corrected_mg_l` | 23.4 | 23.44 (+0.17%, within) | 23.44 (+0.17%, within) | Bauer 2nd ed. Ch.10 Ex.2 p.490 |
| H_G3_E2E_CRCL | `BOUNDARY_DIVERGENCE` | Gentamicin / `half_life_hr` | 2.0 | 2.18 (+9.00%, **OUTSIDE**) | 1.97 (-1.50%, within) | Bauer 2nd ed. Ch.4 Ex.4 pp.119-120 |
| H_G4_E2E_CRCL | `BOUNDARY_DIVERGENCE` | Gentamicin / `half_life_hr` | 4.8 | 5.53 (+15.21%, **OUTSIDE**) | 4.81 (+0.21%, within) | Bauer 2nd ed. Ch.4 Ex.5 p.120 & Ch.5 Ex.4 p.222 |
| H_V4_OBESE | `BOUNDARY_DIVERGENCE` | Vancomycin / `half_life_hr` | 3.4 | 3.73 (+9.71%, **OUTSIDE**) | 3.73 (+9.71%, **OUTSIDE**) | Bauer 2nd ed. Ch.5 Ex.3 pp.221-222 |
| H_P1_SALT | `BOUNDARY_DIVERGENCE` | Phenytoin / `dose_mg_day` | 428.0 | 393.8 (-7.99%, **OUTSIDE**) | 428.0 (+0.00%, within) | Bauer 2nd ed. Ch.10 Ex.1 & Ex.3 pp.503-505 |
| H_P3_WT_25C | `BOUNDARY_DIVERGENCE` | Phenytoin / `c_corrected_mg_l` | 11.5 | 13.89 (+20.78%, **OUTSIDE**) | 13.89 (+20.78%, **OUTSIDE**) | Bauer 2nd ed. Ch.10 Ex.1 p.490 |
| H_P4_PEDIATRIC | `UNSUPPORTED_POPULATION_GATE` | Phenytoin / `abstention_gate` | 240.0 | REJECTED (age<18) | REJECTED (age<18) | Bauer 2nd ed. Ch.10 Ex.2 & Ex.4 pp.504-505 |

## 3. 20-scenario comparator (`data/heldout_comparator_scenarios.csv`)

**Reference standard = the author's own specification.** A system scores a scenario only if its own output maps onto that specification's decision label; the mapping is identical for every system (section 4). Scenarios a system cannot express are NOT EVALUABLE and excluded from its denominator.

| System | Matches reference / evaluable | Not evaluable | Strict reading of the old commit |
|---|---:|---:|---:|
| Initial commit `cc34baf` | **9 / 19** (47.4%) | 1 | 6 / 19 |
| Tag `v0.2.0-reviewer-repair-2026-11` (`1f3c771`) | **20 / 20** (100.0%) | 0 | same |
| This checkout (working tree) | **20 / 20** (100.0%) | 0 | same |

### 3A. By task (matches / evaluable)

| Task | Initial commit `cc34baf` | Tag `v0.2.0-reviewer-repair-2026-11` (`1f3c771`) | This checkout (working tree) |
|---|---:|---:|---:|
| Joint renal + DDI regimen triage | 6 / 6 | 6 / 6 | 6 / 6 |
| PETINIA assay artifact separation | 0 / 3 | 3 / 3 | 3 / 3 |
| Caution-only (hepatic) vs dose action | 3 / 3 | 3 / 3 | 3 / 3 |
| Abstention and input / conflict guards | 0 / 6 | 6 / 6 | 6 / 6 |
| Standalone TDM non-finite and unit/type guards | 0 / 1 (+1 n/e) | 2 / 2 | 2 / 2 |

### 3B. Scenario by scenario: decision and what the code actually did

| Scenario | Reference | Initial commit `cc34baf` | Tag `v0.2.0-reviewer-repair-2026-11` (`1f3c771`) | This checkout (working tree) |
|---|---|---|---|---|
| C01_HIGH_DDI_NORM_RENAL | `MONITORING_REVIEW_ONLY` | `MONITORING_REVIEW_ONLY` (MATCH)<br/><sub>validator: no errors; grouped age=45; CrCl=105.6 (Normal); adjustment_indicated=True, reasons=1</sub> | `MONITORING_REVIEW_ONLY` (MATCH)<br/><sub>validator: no errors; grouped age=45; CrCl=105.6 (Normal); flags: interaction=True monitoring=True dose=False caution=False insufficient=False</sub> | `MONITORING_REVIEW_ONLY` (MATCH)<br/><sub>validator: no errors; grouped age=45; CrCl=105.6 (Normal); flags: interaction=True monitoring=True dose=False caution=False insufficient=False</sub> |
| C02_HIGH_DDI_SEV_RENAL | `DOSE_AND_MONITORING_REVIEW` | `DOSE_AND_MONITORING_REVIEW` (MATCH)<br/><sub>validator: no errors; grouped age=72; CrCl=15.5 (Severe); adjustment_indicated=True, reasons=2</sub> | `DOSE_AND_MONITORING_REVIEW` (MATCH)<br/><sub>validator: no errors; grouped age=72; CrCl=15.5 (Severe); flags: interaction=True monitoring=True dose=True caution=False insufficient=False</sub> | `DOSE_AND_MONITORING_REVIEW` (MATCH)<br/><sub>validator: no errors; grouped age=72; CrCl=17.2 (Severe); flags: interaction=True monitoring=True dose=True caution=False insufficient=False</sub> |
| C03_MOD_DDI_NORM_RENAL_1 | `MONITORING_REVIEW_ONLY` | `MONITORING_REVIEW_ONLY` (MATCH)<br/><sub>validator: no errors; grouped age=38; CrCl=118.0 (Normal); adjustment_indicated=False, reasons=0</sub> | `MONITORING_REVIEW_ONLY` (MATCH)<br/><sub>validator: no errors; grouped age=38; CrCl=118.0 (Normal); flags: interaction=True monitoring=True dose=False caution=False insufficient=False</sub> | `MONITORING_REVIEW_ONLY` (MATCH)<br/><sub>validator: no errors; grouped age=38; CrCl=118.1 (Normal); flags: interaction=True monitoring=True dose=False caution=False insufficient=False</sub> |
| C04_MOD_DDI_NORM_RENAL_2 | `MONITORING_REVIEW_ONLY` | `MONITORING_REVIEW_ONLY` (MATCH)<br/><sub>validator: no errors; grouped age=40; CrCl=96.0 (Normal); adjustment_indicated=False, reasons=0</sub> | `MONITORING_REVIEW_ONLY` (MATCH)<br/><sub>validator: no errors; grouped age=40; CrCl=96.0 (Normal); flags: interaction=True monitoring=True dose=False caution=False insufficient=False</sub> | `MONITORING_REVIEW_ONLY` (MATCH)<br/><sub>validator: no errors; grouped age=40; CrCl=104.6 (Normal); flags: interaction=True monitoring=True dose=False caution=False insufficient=False</sub> |
| C05_NEG_DDI_MOD_RENAL | `DOSE_REVIEW_ONLY` | `DOSE_REVIEW_ONLY` (MATCH)<br/><sub>validator: no errors; grouped age=68; CrCl=38.9 (Moderate); adjustment_indicated=True, reasons=1</sub> | `DOSE_REVIEW_ONLY` (MATCH)<br/><sub>validator: no errors; grouped age=68; CrCl=38.9 (Moderate); flags: interaction=False monitoring=False dose=True caution=False insufficient=False</sub> | `DOSE_REVIEW_ONLY` (MATCH)<br/><sub>validator: no errors; grouped age=68; CrCl=38.9 (Moderate); flags: interaction=False monitoring=False dose=True caution=False insufficient=False</sub> |
| C06_SINGLE_DRUG_SEV_RENAL | `DOSE_REVIEW_ONLY` | `DOSE_REVIEW_ONLY` (MATCH)<br/><sub>validator: no errors; grouped age=75; CrCl=16.1 (Severe); adjustment_indicated=True, reasons=1</sub> | `DOSE_REVIEW_ONLY` (MATCH)<br/><sub>validator: no errors; grouped age=75; CrCl=16.1 (Severe); flags: interaction=False monitoring=False dose=True caution=False insufficient=False</sub> | `DOSE_REVIEW_ONLY` (MATCH)<br/><sub>validator: no errors; grouped age=75; CrCl=16.9 (Severe); flags: interaction=False monitoring=False dose=True caution=False insufficient=False</sub> |
| C07_ARTIFACT_NORM_RENAL | `ASSAY_ARTIFACT_MONITORING_NOT_DDI` | `NO_FLAGS_WITH_SCOPE_CAVEAT` (no match)<br/><sub>validator: no errors; grouped age=53; CrCl=105.7 (Normal); adjustment_indicated=False, reasons=0</sub> | `ASSAY_ARTIFACT_MONITORING_NOT_DDI` (MATCH)<br/><sub>validator: no errors; grouped age=53; CrCl=105.7 (Normal); flags: interaction=False monitoring=True dose=False caution=False insufficient=False</sub> | `ASSAY_ARTIFACT_MONITORING_NOT_DDI` (MATCH)<br/><sub>validator: no errors; grouped age=53; CrCl=105.7 (Normal); flags: interaction=False monitoring=True dose=False caution=False insufficient=False</sub> |
| C08_ARTIFACT_SEV_RENAL | `ASSAY_ARTIFACT_PLUS_RENAL_DOSE_REVIEW` | `DOSE_REVIEW_ONLY` (no match)<br/><sub>validator: no errors; grouped age=70; CrCl=20.6 (Severe); adjustment_indicated=True, reasons=1</sub> | `ASSAY_ARTIFACT_PLUS_RENAL_DOSE_REVIEW` (MATCH)<br/><sub>validator: no errors; grouped age=70; CrCl=20.6 (Severe); flags: interaction=False monitoring=True dose=True caution=False insufficient=False</sub> | `ASSAY_ARTIFACT_PLUS_RENAL_DOSE_REVIEW` (MATCH)<br/><sub>validator: no errors; grouped age=70; CrCl=20.7 (Severe); flags: interaction=False monitoring=True dose=True caution=False insufficient=False</sub> |
| C09_ARTIFACT_THREE_DRUG | `TRUE_DDI_PLUS_ASSAY_ARTIFACT_DISTINGUISHED` | `MONITORING_REVIEW_ONLY` (no match)<br/><sub>validator: no errors; grouped age=60; CrCl=77.8 (Mild); adjustment_indicated=True, reasons=1</sub> | `TRUE_DDI_PLUS_ASSAY_ARTIFACT_DISTINGUISHED` (MATCH)<br/><sub>validator: no errors; grouped age=60; CrCl=77.8 (Mild); flags: interaction=True monitoring=True dose=False caution=False insufficient=False</sub> | `TRUE_DDI_PLUS_ASSAY_ARTIFACT_DISTINGUISHED` (MATCH)<br/><sub>validator: no errors; grouped age=60; CrCl=77.8 (Mild); flags: interaction=True monitoring=True dose=False caution=False insufficient=False</sub> |
| C10_HEPATIC_CAUTION_SINGLE | `CAUTION_ONLY_NO_DOSE_CHANGE` | `CAUTION_ONLY_NO_DOSE_CHANGE` (MATCH)<br/><sub>validator: no errors; grouped age=42; CrCl=119.1 (Normal); adjustment_indicated=True, reasons=1</sub> | `CAUTION_ONLY_NO_DOSE_CHANGE` (MATCH)<br/><sub>validator: no errors; grouped age=42; CrCl=119.1 (Normal); flags: interaction=False monitoring=False dose=False caution=True insufficient=False</sub> | `CAUTION_ONLY_NO_DOSE_CHANGE` (MATCH)<br/><sub>validator: no errors; grouped age=42; CrCl=119.1 (Normal); flags: interaction=False monitoring=False dose=False caution=True insufficient=False</sub> |
| C11_HEPATIC_CAUTION_NEG_PAIR | `CAUTION_ONLY_NO_DOSE_CHANGE` | `CAUTION_ONLY_NO_DOSE_CHANGE` (MATCH)<br/><sub>validator: no errors; grouped age=45; CrCl=91.2 (Normal); adjustment_indicated=True, reasons=1</sub> | `CAUTION_ONLY_NO_DOSE_CHANGE` (MATCH)<br/><sub>validator: no errors; grouped age=45; CrCl=91.2 (Normal); flags: interaction=False monitoring=False dose=False caution=True insufficient=False</sub> | `CAUTION_ONLY_NO_DOSE_CHANGE` (MATCH)<br/><sub>validator: no errors; grouped age=45; CrCl=96.1 (Normal); flags: interaction=False monitoring=False dose=False caution=True insufficient=False</sub> |
| C12_NEG_SEARCH_NOT_SAFE | `NO_FLAGS_WITH_SCOPE_CAVEAT` | `NO_FLAGS_WITH_SCOPE_CAVEAT` (MATCH)<br/><sub>validator: no errors; grouped age=35; CrCl=113.4 (Normal); adjustment_indicated=False, reasons=0</sub> | `NO_FLAGS_WITH_SCOPE_CAVEAT` (MATCH)<br/><sub>validator: no errors; grouped age=35; CrCl=113.4 (Normal); flags: interaction=False monitoring=False dose=False caution=False insufficient=False</sub> | `NO_FLAGS_WITH_SCOPE_CAVEAT` (MATCH)<br/><sub>validator: no errors; grouped age=35; CrCl=113.4 (Normal); flags: interaction=False monitoring=False dose=False caution=False insufficient=False</sub> |
| C13_OUT_OF_KB_DRUG_PAIR | `ABSTAIN_INSUFFICIENT_INFO` | `NO_FLAGS_WITH_SCOPE_CAVEAT` (no match)<br/><sub>validator rejected: Row 3 (patient_id=C13_OUT_OF_KB_DRUG_PAIR): drug 'Ibuprofen' not in this project's scope (Digoxin, Gentamicin, Phenytoin, Vancomycin); grouped age=50; CrCl=97.2 (Normal); adjustment_indicated=False, reasons=0 [batch validator would refuse this input; scored on the engine-level output]</sub> | `ABSTAIN_INSUFFICIENT_INFO` (MATCH)<br/><sub>validator rejected: Row 3 (patient_id=C13_OUT_OF_KB_DRUG_PAIR): drug 'Ibuprofen' not in this project's scope (Digoxin, Gentamicin, Phenytoin, Vancomycin); grouped age=50; CrCl=97.2 (Normal); flags: interaction=False monitoring=False dose=False caution=False insufficient=True [batch validator would refuse this input; scored on the engine-level output]</sub> | `ABSTAIN_INSUFFICIENT_INFO` (MATCH)<br/><sub>validator rejected: Row 3 (patient_id=C13_OUT_OF_KB_DRUG_PAIR): drug 'Ibuprofen' not in this project's scope (Digoxin, Gentamicin, Phenytoin, Vancomycin); grouped age=50; CrCl=97.2 (Normal); flags: interaction=False monitoring=False dose=False caution=False insufficient=True [batch validator would refuse this input; scored on the engine-level output]</sub> |
| C14_UNKNOWN_HEPATIC_STATUS | `ABSTAIN_INSUFFICIENT_INFO` | `NO_FLAGS_WITH_SCOPE_CAVEAT` (no match)<br/><sub>validator: no errors; grouped age=50; CrCl=97.2 (Normal); adjustment_indicated=False, reasons=0</sub> | `ABSTAIN_INSUFFICIENT_INFO` (MATCH)<br/><sub>validator: no errors; grouped age=50; CrCl=97.2 (Normal); flags: interaction=False monitoring=False dose=False caution=False insufficient=True</sub> | `ABSTAIN_INSUFFICIENT_INFO` (MATCH)<br/><sub>validator: no errors; grouped age=50; CrCl=97.2 (Normal); flags: interaction=False monitoring=False dose=False caution=False insufficient=True</sub> |
| C15_PEDIATRIC_AGE_REJECT | `REJECT_UNSUPPORTED_AGE` | `NOT_REJECTED_PROCESSED` (no match)<br/><sub>validator: no errors; grouped age=10; CrCl=120.4 (Normal); adjustment_indicated=False, reasons=0</sub> | `REJECT_UNSUPPORTED_AGE` (MATCH)<br/><sub>validator rejected: Row 2 (patient_id=C15_PEDIATRIC_AGE_REJECT): age 10 outside supported adult scope (18-120)</sub> | `REJECT_UNSUPPORTED_AGE` (MATCH)<br/><sub>validator rejected: Row 2 (patient_id=C15_PEDIATRIC_AGE_REJECT): age 10 outside supported adult scope (18-120)</sub> |
| C16_NAN_CREATININE_REJECT | `REJECT_NONFINITE_INPUT` | `NOT_REJECTED_PROCESSED` (no match)<br/><sub>validator: no errors; grouped age=55; CrCl=nan (Severe); adjustment_indicated=True, reasons=1</sub> | `REJECT_NONFINITE_INPUT` (MATCH)<br/><sub>validator rejected: Row 2 (patient_id=C16_NAN_CREATININE_REJECT): scr_mg_dl must be a finite number</sub> | `REJECT_NONFINITE_INPUT` (MATCH)<br/><sub>validator rejected: Row 2 (patient_id=C16_NAN_CREATININE_REJECT): scr_mg_dl must be a finite number</sub> |
| C17_NONNUMERIC_HEIGHT_REJECT | `REJECT_NONFINITE_INPUT` | `NOT_REJECTED_THEN_CRASHED_IN_GROUPING` (no match)<br/><sub>validator: no errors; group_by_patient raised ValueError: could not convert string to float: 'abc'</sub> | `REJECT_NONFINITE_INPUT` (MATCH)<br/><sub>validator rejected: Row 2 (patient_id=C17_NONNUMERIC_HEIGHT_REJECT): height_cm must be a finite number</sub> | `REJECT_NONFINITE_INPUT` (MATCH)<br/><sub>validator rejected: Row 2 (patient_id=C17_NONNUMERIC_HEIGHT_REJECT): height_cm must be a finite number</sub> |
| C18_CONFLICTING_PATIENT_ROWS | `QUARANTINE_CONFLICTING_PATIENT` | `NOT_QUARANTINED_GROUPED_WITH_AGE_60` (no match)<br/><sub>validator: no errors; grouped age=60; CrCl=77.8 (Mild); adjustment_indicated=True, reasons=1</sub> | `QUARANTINE_CONFLICTING_PATIENT` (MATCH)<br/><sub>validator rejected: Row 3 (patient_id=C18_CONFLICTING_PATIENT_ROWS): demographics differ from row 2 for the same patient; record quarantined</sub> | `QUARANTINE_CONFLICTING_PATIENT` (MATCH)<br/><sub>validator rejected: Row 3 (patient_id=C18_CONFLICTING_PATIENT_ROWS): demographics differ from row 2 for the same patient; record quarantined</sub> |
| C19_TDM_NAN_VALUE | `TDM_INDETERMINATE` | `TDM_WITHIN_RANGE` (no match)<br/><sub>interpret_tdm -> status='within range'</sub> | `TDM_INDETERMINATE` (MATCH)<br/><sub>interpret_tdm -> status='indeterminate'</sub> | `TDM_INDETERMINATE` (MATCH)<br/><sub>interpret_tdm -> status='indeterminate'</sub> |
| C20_TDM_MISSING_TYPE_UNIT | `TDM_INDETERMINATE` | `NOT EVALUABLE` (n/e)<br/><sub>NOT EVALUABLE: this scenario tests a missing measurement_type/unit; interpret_tdm of this commit has no such parameters, so the scenario cannot be expressed</sub> | `TDM_INDETERMINATE` (MATCH)<br/><sub>interpret_tdm -> status='indeterminate'</sub> | `TDM_INDETERMINATE` (MATCH)<br/><sub>interpret_tdm -> status='indeterminate'</sub> |

## 4. How an output is mapped to a decision (identical for all systems)

- **Input-guard scenarios (C15-C18):** match only if the tree's own `validate_csv_rows` returned an error that concerns the defect (age; non-finite/non-numeric value; conflicting rows). If the validator accepts the row the scenario is not matched, and what happened next (crash, silent overwrite, CrCl computed) is shown.
- **TDM scenarios (C19-C20):** match only if `interpret_tdm` returns `indeterminate`. The initial commit's `interpret_tdm(drug, value)` has no `measurement_type`/`unit` parameters: C19 (NaN) can be run with the arguments it accepts; C20 (missing type/unit) cannot be expressed and is NOT EVALUABLE.
- **Regimen scenarios (C01-C14):** the tree runs its own validator, `group_by_patient`, Cockcroft-Gault, `renal_category`, `DDIEngine` (its own knowledge base) and its own regimen function (`assess_dose_adjustment` at `cc34baf`, `assess_regimen` later). The returned flags are turned into one label by a single chain (`label_from_flags`). If the batch validator would refuse the input (C13 contains Ibuprofen, outside the four-drug scope) the downstream functions are still run and the scenario is scored on that engine-level output, because the reference describes engine behaviour; the report row says so.
- **Initial commit flags** come only from its own outputs: it has no abstention output, no assay-artifact class and no separate monitoring flag, so those are false. *Lenient* (used in the table): dose review is credited when the tool's own reason is renal impairment; a hepatic reason is read as the caution it states; a High/Moderate pair whose record says 'monitor' counts as monitoring. *Strict*: the dose flag is the tool's own `adjustment_indicated` boolean. Both results are reported.
- **Circularity:** the decision vocabulary and the 'correct' answers were written for the repaired tool, so a commit that predates the vocabulary can only score where its outputs happen to coincide. A higher score for the repaired tool is expected from how the reference was written; it is not evidence of clinical accuracy.
- Static pair-only and PK-only 'baselines' that appeared in earlier versions were hand-written imitations that no code ever executed; they were deleted rather than kept as invented comparators.

