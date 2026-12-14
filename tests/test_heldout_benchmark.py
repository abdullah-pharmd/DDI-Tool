"""
Tests for scripts/evaluate_heldout_benchmark.py.

These tests check that the benchmark RUNS, really executes the systems it
names, handles missing history, and writes its report. They deliberately do
NOT assert that any system reaches any particular score: a test that forces a
score would make the benchmark unable to report a bad result.
"""
import ast
import os
import subprocess
import sys

import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

import evaluate_heldout_benchmark as bench  # noqa: E402

SYSTEM_KEYS = {"cc34baf", "v0.2.0", "current"}


def _git_ok(*args):
    try:
        subprocess.run(["git", *args], cwd=ROOT, capture_output=True, check=True)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError, OSError):
        return False


HAVE_OLD_HISTORY = _git_ok("rev-parse", "--verify", "cc34baf^{commit}")
HAVE_V020 = _git_ok("rev-parse", "--verify", "v0.2.0-reviewer-repair-2026-11^{commit}")


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    out = tmp_path_factory.mktemp("bench_out")
    return bench.run(str(out))


def test_script_runs_and_writes_report(result):
    path = result["report_path"]
    assert os.path.isfile(path)
    text = open(path, encoding="utf-8").read()
    assert len(text) > 2000
    for needle in ("author's own specification", "circular", "Systems executed",
                   "Held-out PK cases", "20-scenario comparator"):
        assert needle in text


def test_report_goes_to_requested_dir_not_into_the_repo(result):
    assert os.path.abspath(os.path.dirname(result["report_path"])) != ROOT


def test_default_output_dir_is_untracked():
    gitignore = open(os.path.join(ROOT, ".gitignore"), encoding="utf-8").read().splitlines()
    assert any(line.strip() in ("output/", "/output/", "output") for line in gitignore)


def test_exactly_the_three_real_systems_and_no_invented_columns(result):
    comp = result["comparator"]
    assert set(comp["systems"]) == SYSTEM_KEYS
    text = open(result["report_path"], encoding="utf-8").read()
    for dead in ("5703a7c", "pre_repair", "static_ddi_only", "single_pk_only"):
        assert dead not in text


def test_twenty_scenarios_and_counts_are_internally_consistent(result):
    comp = result["comparator"]
    assert len(result["scenarios"]) == 20
    for key, sysrow in comp["systems"].items():
        assert len(sysrow["rows"]) == 20
        for mode in ("lenient", "strict"):
            passed, evaluable, not_eval = comp["totals"][key][mode]
            assert 0 <= passed <= evaluable
            assert evaluable + not_eval == 20


def test_every_pk_case_is_accounted_for(result):
    for key, entry in result["pk"].items():
        if entry["error"]:
            continue
        assert len(entry["rows"]) == len(result["cases"]) == 14
        s = entry["summary"]
        assert 0 <= s["n_within"] <= s["n_evaluable"]
        assert s["n_evaluable"] + s["n_not_evaluable"] + len(s["gate"]) == 14


def test_current_tree_is_executed_from_this_checkout(result):
    cur = result["comparator"]["systems"]["current"]
    assert cur["error"] is None
    assert cur["api"] == "current"
    assert os.path.abspath(cur["tree"]) == ROOT


@pytest.mark.skipif(not HAVE_OLD_HISTORY, reason="needs full git history (commit cc34baf)")
def test_initial_commit_really_executed_from_its_own_tree(result):
    comp = result["comparator"]["systems"]
    old, cur = comp["cc34baf"], comp["current"]
    assert old["error"] is None
    assert old["commit"] == "cc34baf"
    assert old["api"] == "legacy"                       # its own API (assess_dose_adjustment)
    assert os.path.abspath(old["tree"]) != ROOT         # a separate extracted tree
    for module in ("renal.py", "pk_engine.py", "dose_adjustment.py"):
        assert old["receipts"][module] != cur["receipts"][module]


@pytest.mark.skipif(not HAVE_V020, reason="needs the v0.2.0 tag")
def test_v020_tag_really_executed(result):
    v = result["comparator"]["systems"]["v0.2.0"]
    assert v["error"] is None and v["commit"] == "1f3c771" and v["api"] == "current"


@pytest.mark.skipif(not HAVE_OLD_HISTORY, reason="needs full git history (commit cc34baf)")
def test_old_commit_cannot_express_missing_unit_scenario_and_says_so(result):
    row = result["comparator"]["systems"]["cc34baf"]["rows"]["C20_TDM_MISSING_TYPE_UNIT"]
    assert row["ok"] is None and row["decision"] == "NOT EVALUABLE"


def test_without_git_history_old_systems_are_not_evaluable_not_guessed(monkeypatch, tmp_path):
    real_git = bench._git

    def fake_git(*args, check=True):
        if args[0] == "archive" or (args[0] == "rev-parse" and "--verify" in args):
            raise subprocess.CalledProcessError(128, ["git", *args])
        return real_git(*args, check=check)

    monkeypatch.setattr(bench, "_git", fake_git)
    monkeypatch.setattr(bench, "_TREES", {})
    comp = bench.evaluate_comparator(bench.read_csv("heldout_comparator_scenarios.csv"), str(tmp_path))
    for key in ("cc34baf", "v0.2.0"):
        assert comp["systems"][key]["error"]
        assert comp["totals"][key]["lenient"] == [0, 0, 20]
        assert all(r["decision"] == "NOT EVALUABLE" for r in comp["systems"][key]["rows"].values())
    assert comp["systems"]["current"]["error"] is None


def test_scripts_contain_no_assert_statements():
    """Nothing in the benchmark may force or check an outcome by assertion."""
    for name in ("evaluate_heldout_benchmark.py", "benchmark_observer.py"):
        tree = ast.parse(open(os.path.join(ROOT, "scripts", name), encoding="utf-8").read())
        assert not [n for n in ast.walk(tree) if isinstance(n, ast.Assert)], name


def test_label_chain_is_a_plain_deterministic_mapping():
    base = dict(abstain=False, artifact_pair=False, interaction_found=False,
                monitoring_review=False, dose_review=False, cautions=False)
    assert bench.label_from_flags(base) == "NO_FLAGS_WITH_SCOPE_CAVEAT"
    assert bench.label_from_flags({**base, "abstain": True, "dose_review": True}) == "ABSTAIN_INSUFFICIENT_INFO"
    assert bench.label_from_flags({**base, "dose_review": True}) == "DOSE_REVIEW_ONLY"
    assert bench.label_from_flags({**base, "dose_review": True, "monitoring_review": True}) == "DOSE_AND_MONITORING_REVIEW"
    assert bench.label_from_flags({**base, "cautions": True}) == "CAUTION_ONLY_NO_DOSE_CHANGE"
    assert bench.label_from_flags({**base, "artifact_pair": True, "monitoring_review": True}) == "ASSAY_ARTIFACT_MONITORING_NOT_DDI"
