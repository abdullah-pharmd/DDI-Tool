# Contributing

Thanks for looking at DDI-Tool. This is an educational pharmacokinetics and drug-interaction prototype. It is not clinically validated, so the most useful contributions are the ones that make the calculations easier to check.

## Good first contributions
- Compare a result with a worked example from a textbook or a primary paper and open an issue with the page reference.
- Add a test case to `tests/` or a row to `data/heldout_pk_cases.csv`, with the source cited.
- Point out a unit slip, a wrong equation, or a missing boundary condition.
- Improve a docstring or a doc page under `docs/`.

## Ground rules
- `src/` modules are locked by SHA-256 to the `v0.2.0-reviewer-repair-2026-11` release on `main`. Changes belong on a feature branch and must say which behaviour they change.
- Every number the app shows needs a source in the equation trace. No invented constants.
- Interaction entries stay `PENDING pharmacist review` until a licensed pharmacist signs them off. Please do not mark entries as reviewed.
- Keep the app educational: do not add wording that suggests a dose to give a patient.

## Running the checks
```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt     # on Windows: .venv\Scripts\pip
.venv/bin/python -m pytest -q
.venv/bin/streamlit run app.py
```

## Pull requests
Small and focused is best. State what changed, which test covers it, and the source for any new number.
