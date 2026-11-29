"""
Tests for v0.4.0 clinical extensions, PDF TDM formatting, and Streamlit app showcase.
Verifies resolution of all 5 boundary divergences from HELDOUT_BENCHMARK_REPORT.md
plus D3_EXCLUDED (Bauer Ch.6 Ex.4) while preserving pediatric abstention and
v0.2.0 default backward compatibility.
"""
import os
import sys
import tempfile
import warnings
import pytest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from ddi_engine import DDIEngine
from dose_adjustment import assess_regimen
from pk_engine import (
    digoxin_pk,
    gentamicin_pk,
    phenytoin_pk,
    vancomycin_pk,
    winter_tozer_correction,
)
from renal import crcl_cockcroft_gault, crcl_salazar_corcoran, estimate_adult_crcl, renal_category
from report_generator import generate_report
from tdm import interpret_tdm


def test_salazar_corcoran_resolves_hv4_obese_vancomycin():
    # Bauer Ch.5 Ex.3: 35-yr, 150-kg, 165.1-cm female, SCr 0.7 -> Salazar CrCl=184, t1/2=3.4 h
    renal = estimate_adult_crcl(
        age=35, actual_weight_kg=150.0, height_cm=165.1, sex="female", scr_mg_dl=0.7,
        overweight_policy="actual", obese_method="salazar_corcoran",
    )
    assert renal["method"] == "salazar_corcoran"
    assert renal["crcl_ml_min"] == pytest.approx(183.9, abs=0.2)
    vanco = vancomycin_pk(150.0, renal["crcl_ml_min"], 165.1, "female")
    pct_err = abs(vanco["half_life_hr"] - 3.4) / 3.4 * 100.0
    assert pct_err <= 2.0


def test_overweight_actual_policy_resolves_gentamicin_hg3_and_hg4():
    # H_G3_E2E_CRCL: 20-yr, 76-kg, 172.72-cm male, SCr 1.1 -> reported CrCl=115, t1/2=2.0 h
    r3 = crcl_cockcroft_gault(20, 76.0, 172.72, "male", 1.1, overweight_policy="actual")
    g3 = gentamicin_pk(76.0, r3["crcl_ml_min"], 172.72, "male")
    assert abs(g3["half_life_hr"] - 2.0) / 2.0 * 100.0 <= 2.0

    # H_G4_E2E_CRCL: 80-yr, 80-kg, 172.72-cm male, SCr 1.5 -> reported CrCl=44, t1/2=4.8 h
    r4 = crcl_cockcroft_gault(80, 80.0, 172.72, "male", 1.5, overweight_policy="actual")
    g4 = gentamicin_pk(80.0, r4["crcl_ml_min"], 172.72, "male")
    assert abs(g4["half_life_hr"] - 4.8) / 4.8 * 100.0 <= 2.0


def test_jusko_koup_renal_vd_and_salazar_reproduce_d3_excluded():
    # D3_EXCLUDED: 65-yr, 170-kg, 165.1-cm female, SCr 4.7, NYHA III -> Salazar CrCl=22, Vd=288 L
    renal = crcl_salazar_corcoran(65, 170.0, 165.1, "female", 4.7)
    assert renal["crcl_ml_min"] == pytest.approx(21.6, abs=0.5)
    dig = digoxin_pk(170.0, 22.0, "III", 165.1, "female", vd_model="jusko_koup_renal")
    assert dig["vd_model"] == "jusko_koup_renal"
    assert dig["vd_l"] == pytest.approx(288.5, abs=0.2)
    assert abs(dig["vd_l"] - 288.0) / 288.0 * 100.0 <= 2.0


def test_phenytoin_salt_factor_resolves_hp1_salt():
    # H_P1_SALT: 75 kg, Css=12.0 mg/L, phenytoin sodium S=0.92 -> 428.0 mg/day
    res = phenytoin_pk(75.0, 12.0, 177.8, "male", salt_factor=0.92)
    assert res["salt_factor"] == 0.92
    assert res["free_acid_dose_mg_day"] == pytest.approx(393.8, abs=0.2)
    assert res["dose_mg_day"] == pytest.approx(428.0, abs=0.5)


def test_winter_tozer_25c_resolves_hp3_wt_25c():
    # H_P3_WT_25C: C_meas=7.5, Alb=2.2, severe_renal=False, temp=25C -> 11.5 mg/L
    res = winter_tozer_correction(7.5, 2.2, severe_renal_impairment=False, assay_temp_c=25)
    assert res["assay_temp_c"] == 25
    assert res["c_corrected_mg_l"] == pytest.approx(11.54, abs=0.05)
    assert abs(res["c_corrected_mg_l"] - 11.5) / 11.5 * 100.0 <= 2.0


def test_pediatric_and_invalid_option_guards():
    with pytest.raises(ValueError, match="adult"):
        crcl_salazar_corcoran(10, 40.0, 140.0, "male", 0.6)
    with pytest.raises(ValueError, match="adult"):
        estimate_adult_crcl(10, 40.0, 140.0, "male", 0.6, overweight_policy="actual", obese_method="salazar_corcoran")
    with pytest.raises(ValueError):
        crcl_cockcroft_gault(50, 70.0, 175.0, "male", 1.0, overweight_policy="invalid")
    with pytest.raises(ValueError):
        digoxin_pk(70.0, 80.0, "I", 175.0, "male", vd_model="unknown")
    with pytest.raises(ValueError):
        phenytoin_pk(70.0, 15.0, 175.0, "male", salt_factor=1.5)
    with pytest.raises(ValueError):
        winter_tozer_correction(7.5, 2.2, False, assay_temp_c=True)
    with pytest.raises(ValueError):
        winter_tozer_correction(7.5, 2.2, False, assay_temp_c=30)


def test_pdf_report_with_live_tdm():
    renal = estimate_adult_crcl(65, 70.0, 175.0, "male", 1.2)
    cat = renal_category(renal["crcl_ml_min"])
    pk = {"Vancomycin": vancomycin_pk(70.0, renal["crcl_ml_min"], 175.0, "male")}
    engine = DDIEngine(os.path.join(ROOT, "data", "ddi_knowledge_base.csv"))
    ddi = engine.check_all_pairs(["Vancomycin"])
    tdm_res = interpret_tdm("Vancomycin", 650.0, measurement_type="auc24", unit="mg*h/L")
    adj = assess_regimen(cat["category"], ddi, tdm_status=tdm_res["status"], hepatic_flag=False)
    assert adj["dose_review"] is True
    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        out_path = tmp.name
    try:
        generate_report(
            out_path,
            {"Age": 65, "Sex": "male", "Medications": "Vancomycin"},
            renal, cat, pk, ddi, adj, tdm_result=tdm_res,
        )
        assert os.path.exists(out_path) and os.path.getsize(out_path) > 1000
    finally:
        if os.path.exists(out_path):
            os.remove(out_path)


def test_streamlit_app_smoke_presets_tdm_and_no_deprecations():
    from streamlit.testing.v1 import AppTest

    app_path = os.path.join(ROOT, "app.py")
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        at = AppTest.from_file(app_path, default_timeout=15)
        at.run()
        assert not at.exception

        # Switch preset to Bauer D3 (triggers v0.4.0 policy + Digoxin Jusko-Koup)
        at.selectbox(key="preset_choice").set_value(
            "Bauer D3: Obese Renal Digoxin (Salazar-Corcoran + Jusko-Koup)"
        ).run()
        assert not at.exception

        # Switch preset to Bauer P3 (triggers Winter-Tozer + live TDM)
        at.selectbox(key="preset_choice").set_value(
            "Bauer P3: Hypoalbuminemic Phenytoin (Winter-Tozer + Salt Factor)"
        ).run()
        assert not at.exception

    dep_msgs = [str(w.message) for w in caught if "use_container_width" in str(w.message)]
    assert dep_msgs == [], f"Unexpected Streamlit deprecation warnings: {dep_msgs}"
