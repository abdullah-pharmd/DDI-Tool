# Clinical reference sources for numbers shown to users

Every clinical number the app displays or the code applies must have a real source recorded here, or it is removed. This file lists what was checked, where, and when. Statements are paraphrased, not quoted. Access date for all online sources: **2026-12-15**.

Rule applied: a bound that no source states is `None` in `src/tdm.py` (not guessed), and a dose target with no source has no default in the app (the user must enter it).

## Sources checked

| Drug / topic | Source | Identifier | What it says (paraphrase) |
|---|---|---|---|
| Gentamicin | Gentamicin Sulfate Injection, FDA-approved labeling (Hospira), DailyMed | set ID `977180b3-a222-4282-d485-4a3217674305` | Adjust the dosage so prolonged peak levels above 12 mcg/mL (= mg/L) are avoided; avoid trough levels above 2 mcg/mL. The label also notes that intramuscular 1 to 1.5 mg/kg gives peaks of about 4 to 6 mcg/mL. |
| Digoxin | Digoxin Tablets, FDA-approved labeling (ANI), DailyMed | set ID `dba3b3f7-3ff2-4996-8653-b0e54a398bf9` | Serum levels below 0.5 ng/mL are associated with diminished efficacy; levels above 2 ng/mL are associated with increased toxicity without increased benefit. |
| Digoxin oral bioavailability | Lanoxin Tablets, FDA-approved labeling, DailyMed | set ID `d91e3646-4c63-4512-ab22-db39c085c4dc` | Tablet bioavailability 60 to 80%; intravenous 100%. |
| Phenytoin | Dilantin capsules, FDA-approved labeling (Viatris), DailyMed | set ID `86dd27d1-9cee-48ae-b55d-e2d2f7dbc593` | Effective total serum concentration 10 to 20 mcg/mL; unbound concentration 1 to 2 mcg/mL. Section 2.4: the free acid form contains about 8% more drug than the sodium salt on a weight basis. |
| Phenytoin salt factor | Bauer LA. *Applied Clinical Pharmacokinetics*, 2nd ed., Ch.10 pp.503-505 (Examples 1 and 3) | textbook, not accessible online | Sodium salt factor S = 0.92: a free-acid dose of 393.8 mg/day for Css 12 mg/L in a 75 kg patient becomes 428 mg/day of phenytoin sodium. |
| Vancomycin | Rybak MJ et al. ASHP/IDSA/PIDS/SIDP consensus guideline, Am J Health-Syst Pharm 2020;77(11):835-864 | PMID `32191793` | An AUC/MIC of 400 to 600 is suggested for serious MRSA infection. Text confirmed in the executive summary, J Pediatric Infect Dis Soc 2020;9(3):281-284 (PMC7358040). The guideline gives a range, not a single "500". |
| Cockcroft-Gault weight | Bauer, Ch.3 worked examples (via the held-out cases `H_G3_E2E_CRCL`, `H_G4_E2E_CRCL` in `data/heldout_pk_cases.csv`) | textbook | Bauer's own CrCl values of 115 and 44 mL/min reproduce with actual weight (115.2 and 44.4) and not with ideal body weight (103.6 and 38.0). |
| Obese CrCl | Salazar-Corcoran equation, as used by Bauer | textbook | Reproduces the 184 mL/min of `H_V4_OBESE` (183.9). **Not implemented in this tool.** |

## What was applied in code

| Where | Before | Now | Backed by |
|---|---|---|---|
| `src/tdm.py` gentamicin peak | range 5 to 10 mg/L (comment: "conventional dosing peak", no source) | upper limit 12 mg/L only, no lower bound | Hospira gentamicin label |
| `src/tdm.py` gentamicin trough | upper limit 2 mg/L (no source recorded) | upper limit 2 mg/L only, now with a source string | Hospira gentamicin label |
| `src/tdm.py` digoxin | 0.5 to 1.0 ng/mL in `tdm.py`, while `app.py` offered a 0.4 to 2.0 ng/mL target input prefilled with 1.2 | 0.5 to 2.0 ng/mL in `tdm.py`; the `app.py` input is blank | ANI digoxin label |
| `src/tdm.py` phenytoin | 10 to 20 total; 1 to 2 free (no source recorded) | unchanged values, now with a source string | Dilantin label |
| `src/tdm.py` vancomycin | AUC24 400 to 600 | unchanged, now with a source string | Rybak 2020 |
| `src/pk_engine.py` gentamicin peak target | default 8.0 mg/L | no default; user enters it | no label source for 8.0 |
| `src/pk_engine.py` vancomycin AUC24 target | default 500 mg*h/L | no default; user enters it | the guideline gives 400 to 600, not 500 |
| `src/pk_engine.py` phenytoin | free-acid dose only | user must choose free acid or sodium salt; both doses shown | Bauer Ch.10; Dilantin label section 2.4 |
| `app.py` digoxin Css | prefilled 1.2 ng/mL, window 0.4 to 2.0 | blank; the software accepts 0.1 to 3.0 ng/mL as an input window only (not a therapeutic range) | none: input guard only |
| `app.py` phenytoin Css | prefilled 15 mg/L, window 5 to 25 | blank (window 5 to 25 kept as a tool-scope input guard, not a therapeutic range) | none: input guard only |
| `app.py` digoxin oral route | F = 0.7 | F = 0.7 stated as the midpoint of the labelled 60 to 80% | Lanoxin label |

## What could not be sourced (and what happened)

- **Gentamicin target peak 8.0 mg/L, and the 5 to 10 mg/L peak range.** The FDA label does not state them. The default was removed and the range replaced by the labelled upper limit. Other references (local protocols, textbooks that were not accessible) may state such targets; none was cited, so none is used.
- **Digoxin 0.5 to 1.0 ng/mL and the 0.4 lower bound in `app.py`.** The label states only 0.5 (diminished efficacy below) and 2 ng/mL (toxicity above). Narrower targets for specific indications are not evaluated, and the TDM result says so.
- **Vancomycin 500 mg*h/L as a single target.** Only the 400 to 600 range is sourced; the user chooses the target.
- **Bauer's textbook text.** It is not available online, so every statement attributed to it in this file is evidenced only through the worked-example numbers in `data/heldout_pk_cases.csv` and `data/validation_cases.csv`, not through the page itself.

## Not a substitute for review

These sources show where a number came from. They do not make the tool safe for patient care; the interaction table's severities remain the author's grades pending pharmacist review.
