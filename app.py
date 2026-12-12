"""
Educational Four-Drug Pharmacokinetic & Drug Interaction Decision Support Prototype
Faculty of Pharmaceutical Sciences | Educational / Research Software Prototype
Branch: v0.4.0 Clinical Extensions (opt-in Bauer covariate policies + live TDM + Benchmark Explorer)
"""
import csv
import html
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "src"))

import pandas as pd
import streamlit as st
from batch_processing import (
    BATCH_NOT_ASSESSED,
    group_by_patient,
    parse_csv_text,
    results_to_csv,
    screen_patient,
    validate_csv_rows,
)
from ddi_engine import (
    ALERT_ANALYTICAL,
    ALERT_HIGH,
    ALERT_LABELS,
    ALERT_MODERATE,
    ALERT_NEGATIVE_SEARCH,
    ALERT_NOT_IN_KB,
    DDIEngine,
    classify_record,
)
from dose_adjustment import assess_regimen, summarize
from pk_engine import (
    digoxin_maintenance_dose,
    digoxin_pk,
    gentamicin_pk,
    phenytoin_pk,
    vancomycin_pk,
    winter_tozer_correction,
)
from renal import estimate_adult_crcl, renal_category
from report_generator import generate_report
from tdm import THERAPEUTIC_RANGES, interpret_tdm

st.set_page_config(
    page_title="PK and DDI worksheet",
    page_icon=os.path.join(os.path.dirname(__file__), "assets", "favicon.png"),
    layout="wide",
    initial_sidebar_state="collapsed",
)

with open(os.path.join(os.path.dirname(__file__), "assets", "style.css"), encoding="utf-8") as _css:
    st.markdown(f"<style>{_css.read()}</style>", unsafe_allow_html=True)

st.markdown("""
<div class="masthead">
    <div class="mast-left"><span class="mark">PK<i>/</i>DDI</span><span class="ver">v0.4.0</span></div>
    <div class="mast-right">Educational prototype &middot; adults only &middot; not clinically validated</div>
</div>
<h1 class="doc-title">Pharmacokinetics and interaction worksheet</h1>
<p class="doc-sub">Four adult drugs, deterministic equations, and the source of each equation shown next to the result. Built for teaching and for checking a hand calculation.</p>
<div class="notice"><b>Educational prototype.</b> Not clinically validated. Not valid for acute kidney injury, dialysis or CRRT, or for patients under 18. Interaction entries remain <code>PENDING pharmacist review</code>.</div>
""", unsafe_allow_html=True)
with st.expander("Full scope and limits"):
    st.markdown(
        "This prototype covers four adult medications (gentamicin, vancomycin, digoxin, phenytoin). "
        "Renal category and drug-pair flags are displayed independently: renal function does not escalate or alter "
        "drug-pair text, and no dosing interval is changed automatically. Adult renal staging uses Cockcroft-Gault (1976) "
        "with an optional Salazar-Corcoran (1988) estimate. Pharmacokinetic models follow Bauer (2nd ed.) and Richens and Dunlop (1975). "
        "The interaction lookup is a 6-pair, literature-indexed table."
    )

def _section(num, title, note=""):
    n = f'<span class="section-no">{num}</span>' if num else ""
    t = f'<span class="section-note">{html.escape(note)}</span>' if note else ""
    st.markdown(f'<div class="section-head">{n}<span class="section-title">{html.escape(title)}</span>{t}</div>', unsafe_allow_html=True)

DRUGS = ["Gentamicin", "Vancomycin", "Digoxin", "Phenytoin"]
BASE_DIR = os.path.dirname(__file__)
DATA_PATH = os.path.join(BASE_DIR, "data", "ddi_knowledge_base.csv")
HEPATIC_OPTIONS = {"No": False, "Yes": True, "Unknown": None}

POLICY_V020 = "v0.2.0 Baseline Policy (CG IBW/ABW + Fixed Digoxin 7.0 L/kg)"
POLICY_V040 = "v0.4.0 Bauer Clinical Extensions (1.0-1.3x Actual + Salazar-Corcoran + Jusko-Koup Vd)"

PRESETS = {
    "Custom Input": None,
    "Bauer V2: Impaired-Renal Vancomycin + Gentamicin": {
        "pt_age": 50, "pt_sex": "male", "pt_weight": 70.0, "pt_height": 177.8,
        "pt_scr": 3.5, "pt_hepatic": "No",
        "pt_drugs": ["Vancomycin", "Gentamicin"],
        "pk_policy": POLICY_V020,
        "tdm_enabled": False,
    },
    "Bauer D3: Obese Renal Digoxin (Salazar-Corcoran + Jusko-Koup)": {
        "pt_age": 65, "pt_sex": "female", "pt_weight": 170.0, "pt_height": 165.1,
        "pt_scr": 4.7, "pt_hepatic": "No",
        "pt_drugs": ["Digoxin"],
        "dig_nyha": "III", "dig_css": 0.8, "dig_route": "Oral tablet (F = 0.7)",
        "pk_policy": POLICY_V040,
        "tdm_enabled": False,
    },
    "Bauer P3: Hypoalbuminemic Phenytoin (Winter-Tozer + Salt Factor)": {
        "pt_age": 50, "pt_sex": "male", "pt_weight": 75.0, "pt_height": 177.8,
        "pt_scr": 0.9, "pt_hepatic": "No",
        "pt_drugs": ["Phenytoin"],
        "pht_css": 12.0, "pht_formulation": "Phenytoin sodium (S = 0.92, capsules/IV)",
        "wt_enabled": True, "wt_cmeas": 7.5, "wt_alb": 2.2, "wt_temp": 25,
        "pk_policy": POLICY_V040,
        "tdm_enabled": True, "tdm_drug": "Phenytoin",
        "tdm_type": "total_steady_state", "tdm_val": 7.5,
    },
    "PETINIA Assay Interference Demo (Vancomycin + Digoxin)": {
        "pt_age": 53, "pt_sex": "male", "pt_weight": 70.0, "pt_height": 175.0,
        "pt_scr": 0.8, "pt_hepatic": "No",
        "pt_drugs": ["Vancomycin", "Digoxin"],
        "dig_nyha": "I", "dig_css": 1.0, "dig_route": "Oral tablet (F = 0.7)",
        "pk_policy": POLICY_V020,
        "tdm_enabled": False,
    },
}

SAMPLE_BATCH_CSV = "\n".join([
    "patient_id,age,sex,weight_kg,height_cm,scr_mg_dl,hepatic_impairment,drug,nyha_class",
    "DEMO_01,45,male,72,178,0.9,No,Vancomycin,",
    "DEMO_01,45,male,72,178,0.9,No,Gentamicin,",
    "DEMO_02,72,female,60,162,2.8,No,Vancomycin,",
    "DEMO_02,72,female,60,162,2.8,No,Gentamicin,",
    "DEMO_03,53,male,70,175,0.8,No,Vancomycin,",
    "DEMO_03,53,male,70,175,0.8,No,Digoxin,I",
    "DEMO_04,42,male,70,175,0.8,Yes,Phenytoin,",
])

ALERT_STYLE_MAP = {
    ALERT_HIGH: ("triage-high", "background:#F6E8E5; color:#8E2B2B; border:1px solid #E4C0BA;"),
    ALERT_MODERATE: ("triage-mod", "background:#F6EEDB; color:#8A5B00; border:1px solid #E4D3A8;"),
    ALERT_ANALYTICAL: ("triage-artifact", "background:#ECECF2; color:#4A4A6A; border:1px solid #CFCFDD;"),
    ALERT_NEGATIVE_SEARCH: ("triage-none", "background:#D8D3C8; color:#4B4741; border:1px solid #D8D3C8;"),
    ALERT_NOT_IN_KB: ("triage-unknown", "background:#EFEBE1; color:#4B4741; border:1px solid #D8D3C8;"),
}


def _init_session_defaults():
    defaults = {
        "preset_choice": "Custom Input",
        "pk_policy": POLICY_V020,
        "pt_age": 65,
        "pt_sex": "male",
        "pt_weight": 70.0,
        "pt_height": 175.0,
        "pt_scr": 1.0,
        "pt_hepatic": "No",
        "pt_drugs": ["Vancomycin", "Gentamicin"],
        "dig_nyha": "I",
        "dig_css": 1.2,
        "dig_route": "IV (F = 1.0)",
        "pht_css": 15.0,
        "pht_formulation": "Free acid (S = 1.0, suspension/chewable)",
        "wt_enabled": False,
        "wt_cmeas": 8.0,
        "wt_alb": 2.5,
        "wt_temp": 37,
        "tdm_enabled": False,
        "tdm_drug": "Vancomycin",
        "tdm_type": "auc24",
        "tdm_val": 480.0,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def _apply_preset():
    choice = st.session_state.get("preset_choice", "Custom Input")
    cfg = PRESETS.get(choice)
    if cfg is None:
        return
    for k, v in cfg.items():
        st.session_state[k] = v


_init_session_defaults()

tab_single, tab_batch, tab_bench = st.tabs([
    "Single patient",
    "Batch (CSV)",
    "Verification",
])

# ============================================================
# TAB 1: Single Patient Workstation
# ============================================================
with tab_single:
    pcol1, pcol2 = st.columns([1, 1])
    with pcol1:
        st.selectbox(
            "Load Verified Clinical Showcase Preset",
            list(PRESETS.keys()),
            key="preset_choice",
            on_change=_apply_preset,
        )
    with pcol2:
        pk_policy = st.selectbox(
            "Pharmacokinetic & Renal Calculation Policy",
            [POLICY_V020, POLICY_V040],
            key="pk_policy",
        )

    use_v040 = pk_policy == POLICY_V040
    overweight_policy = "actual" if use_v040 else "ibw"
    obese_method = "salazar_corcoran" if use_v040 else "cockcroft_gault_abw"
    digoxin_vd_model = "jusko_koup_renal" if use_v040 else "fixed_7"

    col_input, col_renal = st.columns([3, 2])

    with col_input:
        _section("01", "Patient")
        c1, c2, c3 = st.columns(3)
        with c1:
            age = st.number_input("Age (years, adult >= 18)", min_value=18, max_value=120, key="pt_age")
            sex = st.selectbox("Biological Sex", ["male", "female"], key="pt_sex")
        with c2:
            weight_kg = st.number_input("Total Weight (kg)", min_value=1.0, step=0.5, key="pt_weight")
            height_cm = st.number_input("Height (cm)", min_value=50.0, step=0.5, key="pt_height")
        with c3:
            scr = st.number_input("Serum Creatinine (mg/dL)", min_value=0.1, step=0.1, key="pt_scr")
            hepatic_choice = st.selectbox("Hepatic Impairment Status", ["No", "Yes", "Unknown"], key="pt_hepatic")
            hepatic_flag = HEPATIC_OPTIONS[hepatic_choice]

        _section("", "Medications")
        selected_drugs = st.multiselect(
            "Select medications for concurrent regimen evaluation",
            DRUGS,
            key="pt_drugs",
        )

        nyha_class = st.session_state.get("dig_nyha", "I")
        digoxin_css_target = st.session_state.get("dig_css", 1.2)
        digoxin_route = st.session_state.get("dig_route", "IV (F = 1.0)")
        if "Digoxin" in selected_drugs:
            dc1, dc2, dc3 = st.columns(3)
            with dc1:
                nyha_class = st.selectbox(
                    "NYHA Heart Failure Class",
                    ["I", "II", "III", "IV"],
                    key="dig_nyha",
                )
            with dc2:
                digoxin_css_target = st.number_input(
                    "Digoxin Target Css (ng/mL)", min_value=0.4, max_value=2.0, step=0.1, key="dig_css"
                )
            with dc3:
                digoxin_route = st.selectbox("Digoxin Route", ["IV (F = 1.0)", "Oral tablet (F = 0.7)"], key="dig_route")

    try:
        renal_result = estimate_adult_crcl(
            age, weight_kg, height_cm, sex, scr,
            overweight_policy=overweight_policy,
            obese_method=obese_method,
        )
        cat_result = renal_category(renal_result["crcl_ml_min"])
        crcl_val = renal_result["crcl_ml_min"]
        category = cat_result["category"]

        stage_class = {
            "Normal": "stage-normal",
            "Mild": "stage-mild",
            "Moderate": "stage-moderate",
            "Severe": "stage-severe",
        }.get(category, "stage-mild")

        with col_renal:
            _section("02", "Renal function", "independent of the interaction lookup")
            st.markdown(f"""
            <div style="background:#FDFCF9; border:1px solid #D8D3C8; border-radius:2px; padding:1.2rem; ">
                <div style="font-size:0.75rem; color:#7A756B; font-weight:700; text-transform:uppercase; letter-spacing:0.04em;">Estimated Creatinine Clearance</div>
                <div style="font-size:2.2rem; font-weight:800; color:#1D1C1A; margin:0.25rem 0; font-variant-numeric:tabular-nums;">
                    {crcl_val:.1f} <span style="font-size:1rem; font-weight:500; color:#7A756B;">mL/min</span>
                </div>
                <div style="margin: 0.4rem 0 0.8rem 0;">
                    <span class="stage-badge {stage_class}">{html.escape(category)} Renal Category</span>
                </div>
                <div style="font-size:0.8rem; color:#4B4741; border-top:1px solid #EFEBE1; padding-top:0.6rem; line-height:1.5;">
                    <b>Dosing Weight Basis:</b> {html.escape(renal_result['weight_basis'])}<br/>
                    <b>Method:</b> {html.escape(renal_result.get('method', 'cockcroft_gault'))} | FDA Guidance Staging (independent from DDI lookup)
                </div>
            </div>
            """, unsafe_allow_html=True)
    except ValueError as e:
        st.error(f"Renal computation error: {e}")
        st.stop()

    st.markdown("---")
    _section("03", "Pharmacokinetic profile")
    if not selected_drugs:
        st.info("Select one or more medications above to compute deterministic pharmacokinetic parameters.")

    pk_results = {}
    wt_albumin_for_tdm = None
    for drug in selected_drugs:
        try:
            if drug == "Gentamicin":
                res = gentamicin_pk(weight_kg, renal_result["crcl_ml_min"], height_cm, sex)
                pk_results[drug] = res
                st.markdown(f"""
                <div class="card-surface">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.6rem;">
                        <span style="font-size:1.05rem; font-weight:700; color:#1D1C1A;">Gentamicin (One-Compartment Model)</span>
                        <span style="font-size:0.75rem; background:#EFEBE1; color:#4B4741; padding:0.2rem 0.5rem; border-radius:2px; font-weight:600;">Aminoglycoside</span>
                    </div>
                    <div class="lab-metric-grid">
                        <div class="lab-metric-box">
                            <div class="lab-metric-label">Distribution Vol (Vd)</div>
                            <div class="lab-metric-val">{res['vd_l']}<span class="lab-metric-unit">L</span></div>
                        </div>
                        <div class="lab-metric-box">
                            <div class="lab-metric-label">Elimination Rate (ke)</div>
                            <div class="lab-metric-val">{res['ke_per_hr']:.4f}<span class="lab-metric-unit">hr⁻¹</span></div>
                        </div>
                        <div class="lab-metric-box">
                            <div class="lab-metric-label">Systemic Clearance</div>
                            <div class="lab-metric-val">{res['cl_l_hr']:.2f}<span class="lab-metric-unit">L/hr</span></div>
                        </div>
                        <div class="lab-metric-box">
                            <div class="lab-metric-label">Half-Life (t½)</div>
                            <div class="lab-metric-val">{res['half_life_hr']:.2f}<span class="lab-metric-unit">hr</span></div>
                        </div>
                        <div class="lab-metric-box lab-metric-target">
                            <div class="lab-metric-label">Initial Loading Dose</div>
                            <div class="lab-metric-val">{res['loading_dose_mg']:.1f}<span class="lab-metric-unit">mg</span></div>
                        </div>
                    </div>
                    <div style="font-size:0.75rem; color:#7A756B; margin-top:0.5rem;">
                        <b>Equation Trace:</b> ke = 0.00293 × CrCl + 0.014 | Vd = 0.26 L/kg | {html.escape(res['reference'])}
                    </div>
                </div>
                """, unsafe_allow_html=True)

            elif drug == "Vancomycin":
                res = vancomycin_pk(weight_kg, renal_result["crcl_ml_min"], height_cm, sex)
                pk_results[drug] = res
                st.markdown(f"""
                <div class="card-surface">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.6rem;">
                        <span style="font-size:1.05rem; font-weight:700; color:#1D1C1A;">Vancomycin (Matzke Weight-Adjusted Model)</span>
                        <span style="font-size:0.75rem; background:#EFEBE1; color:#4B4741; padding:0.2rem 0.5rem; border-radius:2px; font-weight:600;">Glycopeptide</span>
                    </div>
                    <div class="lab-metric-grid">
                        <div class="lab-metric-box">
                            <div class="lab-metric-label">Distribution Vol (Vd)</div>
                            <div class="lab-metric-val">{res['vd_l']}<span class="lab-metric-unit">L</span></div>
                        </div>
                        <div class="lab-metric-box">
                            <div class="lab-metric-label">Systemic CL</div>
                            <div class="lab-metric-val">{res['cl_ml_min']:.2f}<span class="lab-metric-unit">mL/min</span></div>
                        </div>
                        <div class="lab-metric-box">
                            <div class="lab-metric-label">Elimination (k)</div>
                            <div class="lab-metric-val">{res['k_per_hr']:.4f}<span class="lab-metric-unit">hr⁻¹</span></div>
                        </div>
                        <div class="lab-metric-box">
                            <div class="lab-metric-label">Half-Life (t½)</div>
                            <div class="lab-metric-val">{res['half_life_hr']:.2f}<span class="lab-metric-unit">hr</span></div>
                        </div>
                        <div class="lab-metric-box lab-metric-target">
                            <div class="lab-metric-label">Target Daily Dose (AUC 500, MRSA scope)</div>
                            <div class="lab-metric-val">{res['daily_dose_mg']:.0f}<span class="lab-metric-unit">mg/day</span></div>
                        </div>
                    </div>
                    <div style="font-size:0.75rem; color:#7A756B; margin-top:0.5rem;">
                        <b>Equation Trace:</b> CL = 0.695 × CrCl + 0.05 × Wt | AUC24 500 mg·hr/L (serious MRSA infection scope) | {html.escape(res['reference'])}
                    </div>
                </div>
                """, unsafe_allow_html=True)

            elif drug == "Digoxin":
                res = digoxin_pk(
                    weight_kg, renal_result["crcl_ml_min"], nyha_class, height_cm, sex,
                    vd_model=digoxin_vd_model,
                )
                f_bio = 1.0 if digoxin_route.startswith("IV") else 0.7
                dose_res = digoxin_maintenance_dose(
                    res["cl_ml_min_unrounded"], css_target_ng_ml=digoxin_css_target, bioavailability=f_bio
                )
                res_with_dose = {**res, "maintenance_dose_ug_day": round(dose_res["dose_ug_per_tau"], 1)}
                pk_results[drug] = res_with_dose
                vd_eq = (
                    "Vd = [226 + 298×CrCl/(29.1+CrCl)] × Wt_vd/70"
                    if digoxin_vd_model == "jusko_koup_renal"
                    else "Vd = 7.0 × Wt_vd"
                )
                st.markdown(f"""
                <div class="card-surface">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.6rem;">
                        <span style="font-size:1.05rem; font-weight:700; color:#1D1C1A;">Digoxin (Jusko-Koup Model — {html.escape(digoxin_vd_model)})</span>
                        <span style="font-size:0.75rem; background:#EFEBE1; color:#4B4741; padding:0.2rem 0.5rem; border-radius:2px; font-weight:600;">Cardiac Glycoside (NYHA {html.escape(nyha_class)})</span>
                    </div>
                    <div class="lab-metric-grid">
                        <div class="lab-metric-box">
                            <div class="lab-metric-label">Distribution Vol (Vd)</div>
                            <div class="lab-metric-val">{res['vd_l']:.1f}<span class="lab-metric-unit">L</span></div>
                        </div>
                        <div class="lab-metric-box">
                            <div class="lab-metric-label">Total Clearance</div>
                            <div class="lab-metric-val">{res['cl_ml_min']:.2f}<span class="lab-metric-unit">mL/min</span></div>
                        </div>
                        <div class="lab-metric-box">
                            <div class="lab-metric-label">Non-Renal CL</div>
                            <div class="lab-metric-val">{res['cl_nr_used']}<span class="lab-metric-unit">mL/min</span></div>
                        </div>
                        <div class="lab-metric-box">
                            <div class="lab-metric-label">Half-Life (t½)</div>
                            <div class="lab-metric-val">{res['half_life_hr']:.1f}<span class="lab-metric-unit">hr</span></div>
                        </div>
                        <div class="lab-metric-box lab-metric-target">
                            <div class="lab-metric-label">Maintenance Dose (F={f_bio})</div>
                            <div class="lab-metric-val">{res_with_dose['maintenance_dose_ug_day']:.1f}<span class="lab-metric-unit">µg/day</span></div>
                        </div>
                    </div>
                    <div style="font-size:0.75rem; color:#7A756B; margin-top:0.5rem;">
                        <b>Equation Trace:</b> CL = 1.303 × CrCl + ClNR(NYHA); {vd_eq}; Dose = Css × CL × τ / F | {html.escape(res['reference'])}
                    </div>
                </div>
                """, unsafe_allow_html=True)

            elif drug == "Phenytoin":
                p1, p2 = st.columns(2)
                with p1:
                    css_target = st.number_input(
                        "Target Steady-State Total Css (mg/L, tool window 5.0-25.0)",
                        min_value=5.0, max_value=25.0, step=1.0, key="pht_css",
                    )
                with p2:
                    form_choice = st.selectbox(
                        "Phenytoin Formulation Salt Factor (S)",
                        [
                            "Free acid (S = 1.0, suspension/chewable)",
                            "Phenytoin sodium (S = 0.92, capsules/IV)",
                        ],
                        key="pht_formulation",
                    )
                salt_factor = 0.92 if "0.92" in form_choice else 1.0
                res = phenytoin_pk(weight_kg, css_target, height_cm, sex, salt_factor=salt_factor)
                pk_results[drug] = res
                st.markdown(f"""
                <div class="card-surface">
                    <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:0.6rem;">
                        <span style="font-size:1.05rem; font-weight:700; color:#1D1C1A;">Phenytoin (Michaelis-Menten Capacity-Limited Kinetics)</span>
                        <span style="font-size:0.75rem; background:#EFEBE1; color:#4B4741; padding:0.2rem 0.5rem; border-radius:2px; font-weight:600;">Antiepileptic (S={salt_factor})</span>
                    </div>
                    <div class="lab-metric-grid">
                        <div class="lab-metric-box">
                            <div class="lab-metric-label">Max Velocity (Vmax)</div>
                            <div class="lab-metric-val">{res['vmax_mg_day']:.0f}<span class="lab-metric-unit">mg/day</span></div>
                        </div>
                        <div class="lab-metric-box">
                            <div class="lab-metric-label">Michaelis Const (Km)</div>
                            <div class="lab-metric-val">{res['km_mg_l']}<span class="lab-metric-unit">mg/L</span></div>
                        </div>
                        <div class="lab-metric-box">
                            <div class="lab-metric-label">Target Css (Acid Dose)</div>
                            <div class="lab-metric-val">{res['css_target_mg_l']}<span class="lab-metric-unit">mg/L ({res['free_acid_dose_mg_day']:.1f} mg)</span></div>
                        </div>
                        <div class="lab-metric-box lab-metric-target">
                            <div class="lab-metric-label">Calculated Daily Dose (S={salt_factor})</div>
                            <div class="lab-metric-val">{res['dose_mg_day']:.1f}<span class="lab-metric-unit">mg/day</span></div>
                        </div>
                    </div>
                    <div style="font-size:0.75rem; color:#7A756B; margin-top:0.5rem;">
                        <b>Equation Trace:</b> Dose = [(Vmax × Css) / (Km + Css)] / S | {html.escape(res['reference'])}
                    </div>
                </div>
                """, unsafe_allow_html=True)

                wt_enabled = st.checkbox(
                    "Apply Winter-Tozer Hypoalbuminemia / Uremic Phenytoin Total-Level Correction",
                    key="wt_enabled",
                )
                if wt_enabled:
                    wc1, wc2, wc3 = st.columns(3)
                    with wc1:
                        c_meas = st.number_input("Measured Total Phenytoin (mg/L)", min_value=0.1, step=0.5, key="wt_cmeas")
                    with wc2:
                        alb_val = st.number_input("Serum Albumin (g/dL)", min_value=0.5, max_value=6.0, step=0.1, key="wt_alb")
                    with wc3:
                        assay_temp = st.selectbox("Assay Calibration Temp (°C)", [37, 25], key="wt_temp")
                    wt_albumin_for_tdm = alb_val
                    sev_renal_wt = crcl_val < 10.0
                    wt_res = winter_tozer_correction(
                        c_meas, alb_val, severe_renal_impairment=sev_renal_wt, assay_temp_c=assay_temp
                    )
                    pk_results["Phenytoin (Winter-Tozer)"] = wt_res
                    st.info(
                        f"**Albumin-Normalized Total Phenytoin:** `{wt_res['c_corrected_mg_l']} mg/L` "
                        f"(measured `{c_meas} mg/L` at Alb `{alb_val} g/dL`; {wt_res['equation_used']})."
                    )
        except (ValueError, NotImplementedError) as e:
            st.error(f"{drug} parameter calculation: {e}")

    st.markdown("---")
    _section("04", "Interaction lookup", "6 sourced pairs")
    ddi_findings = []
    if len(selected_drugs) >= 2:
        try:
            engine = DDIEngine(DATA_PATH)
            ddi_findings = engine.check_all_pairs(selected_drugs)

            for f in ddi_findings:
                alert_class = f.get("alert_class") or classify_record(f)
                badge_label = ALERT_LABELS[alert_class]
                card_class, badge_style = ALERT_STYLE_MAP[alert_class]
                pair_title = f"{html.escape(f['drug_a'])} + {html.escape(f['drug_b'])}"

                if f["pair_found_in_kb"]:
                    st.markdown(f"""
                    <div class="triage-card {card_class}">
                        <div style="display:flex; justify-content:space-between; align-items:center; gap:0.5rem; margin-bottom:0.45rem;">
                            <span style="font-size:1rem; font-weight:700; color:#1D1C1A;">{pair_title}</span>
                            <span style="font-size:0.72rem; font-weight:700; padding:0.2rem 0.55rem; border-radius:2px; {badge_style}">{html.escape(badge_label)}</span>
                        </div>
                        <div style="font-size:0.84rem; color:#4B4741; line-height:1.45; margin:0.2rem 0;">
                            <b>Category:</b> {html.escape(f.get('interaction_category', ''))} &nbsp;|&nbsp;
                            <b>Severity:</b> {html.escape(f.get('severity', ''))} &nbsp;|&nbsp;
                            <b>Evidence Level:</b> {html.escape(f.get('evidence_level', ''))}
                        </div>
                        <div style="font-size:0.86rem; color:#4B4741; line-height:1.45; margin:0.2rem 0;"><b>Observed Effect:</b> {html.escape(f.get('effect', ''))}</div>
                        <div style="font-size:0.86rem; color:#4B4741; line-height:1.45; margin:0.2rem 0;"><b>Proposed / Known Mechanism:</b> {html.escape(f.get('mechanism', ''))}</div>
                        <div style="font-size:0.86rem; color:#4B4741; line-height:1.45; margin:0.2rem 0;"><b>Clinical Recommendation:</b> {html.escape(f.get('clinical_recommendation', ''))}</div>
                        <div style="font-size:0.78rem; color:#4B4741; line-height:1.4; margin:0.25rem 0;">
                            <b>Source Population:</b> {html.escape(f.get('source_population', 'N/A'))} &nbsp;|&nbsp;
                            <b>Verification Status:</b> {html.escape(f.get('last_verified', ''))} ({html.escape(f.get('reviewer_signoff', ''))})
                        </div>
                        <div style="font-size:0.75rem; color:#7A756B; margin-top:0.35rem;"><b>Reference:</b> {html.escape(f.get('reference', ''))}</div>
                    </div>
                    """, unsafe_allow_html=True)
                else:
                    st.markdown(f"""
                    <div class="triage-card {card_class}">
                        <div style="display:flex; justify-content:space-between; align-items:center; gap:0.5rem; margin-bottom:0.35rem;">
                            <span style="font-size:0.95rem; font-weight:700; color:#4B4741;">{pair_title}</span>
                            <span style="font-size:0.72rem; font-weight:700; padding:0.2rem 0.55rem; border-radius:2px; {badge_style}">{html.escape(badge_label)}</span>
                        </div>
                        <div style="font-size:0.82rem; color:#4B4741;">{html.escape(f.get('note', ''))}</div>
                    </div>
                    """, unsafe_allow_html=True)
        except FileNotFoundError:
            st.warning("DDI database file not located at expected path.")
    else:
        st.info("Select at least two concurrent medications above to run pairwise lookup.")

    st.markdown("---")
    _section("05", "Drug monitoring", "optional")
    tdm_result = None
    tdm_status_arg = None
    tdm_enabled = st.checkbox(
        "Include Measured TDM Concentration (Optional — Qualitative Flag Only)",
        key="tdm_enabled",
    )
    if tdm_enabled:
        avail_tdm_drugs = selected_drugs if selected_drugs else DRUGS
        if st.session_state.get("tdm_drug") not in avail_tdm_drugs:
            st.session_state["tdm_drug"] = avail_tdm_drugs[0]
        tc1, tc2, tc3 = st.columns(3)
        with tc1:
            tdm_drug = st.selectbox("Monitored Medication", avail_tdm_drugs, key="tdm_drug")
        valid_types = list(THERAPEUTIC_RANGES[tdm_drug.lower()].keys())
        if st.session_state.get("tdm_type") not in valid_types:
            st.session_state["tdm_type"] = valid_types[0]
        with tc2:
            tdm_type = st.selectbox("Measurement Type", valid_types, key="tdm_type")
        expected_unit = THERAPEUTIC_RANGES[tdm_drug.lower()][tdm_type][2]
        with tc3:
            tdm_val = st.number_input(f"Measured Value ({expected_unit})", min_value=0.0, step=0.5, key="tdm_val")

        tdm_context = {
            "renal_or_hepatic_disease": (category in ("Moderate", "Severe")) or (hepatic_flag is True),
        }
        if wt_albumin_for_tdm is not None:
            tdm_context["albumin_g_dl"] = wt_albumin_for_tdm

        tdm_result = interpret_tdm(
            tdm_drug, tdm_val, measurement_type=tdm_type, unit=expected_unit, context=tdm_context
        )
        tdm_status_arg = tdm_result["status"]
        rng = tdm_result.get("range")
        rng_label = f"{rng[0] if rng[0] is not None else '<='} – {rng[1]} {rng[2]}" if rng else "N/A"
        st.info(
            f"**TDM Flag ({tdm_drug} {tdm_type}):** `{tdm_result['status'].upper()}` "
            f"(Measured: `{tdm_val} {expected_unit}`, Reference: `{rng_label}`). "
            f"{'; '.join(tdm_result['limitations']) if tdm_result['limitations'] else tdm_result['note']}"
        )

    st.markdown("---")
    _section("06", "Regimen summary")
    assessment = assess_regimen(
        renal_category=cat_result["category"],
        ddi_findings=ddi_findings,
        tdm_status=tdm_status_arg,
        hepatic_flag=hepatic_flag,
    )
    summary = summarize(assessment)

    if assessment["dose_review"]:
        box_bg, box_border, title_col = "#F6E8E5", "#E4C0BA", "#8E2B2B"
    elif assessment["monitoring_review"] or assessment["cautions"] or assessment["insufficient_information"]:
        box_bg, box_border, title_col = "#F6EEDB", "#E4D3A8", "#6B4400"
    else:
        box_bg, box_border, title_col = "#F4F1EA", "#D8D3C8", "#4B4741"

    st.markdown(f"""
    <div style="background:{box_bg}; border:1px solid {box_border}; border-radius:2px; padding:1rem 1.25rem; margin-bottom:0.75rem;">
        <div style="font-size:0.95rem; font-weight:700; color:{title_col}; margin-bottom:0.45rem;">{html.escape(summary['headline'])}</div>
        <div style="font-size:0.83rem; color:#4B4741; line-height:1.5;">
            <b>Interaction Found:</b> {'YES' if assessment['interaction_found'] else 'NO'} &nbsp;|&nbsp;
            <b>Monitoring Review:</b> {'YES' if assessment['monitoring_review'] else 'NO'} &nbsp;|&nbsp;
            <b>Dose Review:</b> {'YES' if assessment['dose_review'] else 'NO'} &nbsp;|&nbsp;
            <b>Caution Only:</b> {'YES' if assessment['cautions'] else 'NO'} &nbsp;|&nbsp;
            <b>Insufficient Information:</b> {'YES' if assessment['insufficient_information'] else 'NO'} &nbsp;|&nbsp;
            <b>Not Assessed:</b> {html.escape(', '.join(assessment['not_assessed']) or 'None')}
        </div>
    </div>
    """, unsafe_allow_html=True)
    for line in summary["lines"]:
        st.markdown(f"- {line}")
    st.caption(assessment["note"])

    st.markdown("---")
    _section("07", "Report", "PDF export")
    st.caption("Generates a timestamped educational/research PDF summary mirroring all inputs, equation traces, DDI cards, TDM flag (if enabled), and review flags.")

    if st.button("Generate Audited PDF Summary", type="primary"):
        patient_info = {
            "Age": age,
            "Sex": sex,
            "Weight (kg)": weight_kg,
            "Height (cm)": height_cm,
            "SCr (mg/dL)": scr,
            "Hepatic Impairment": hepatic_choice,
            "PK Policy": pk_policy,
            "Medications": ", ".join(selected_drugs),
        }
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            generate_report(
                tmp.name, patient_info, renal_result, cat_result,
                pk_results, ddi_findings, assessment, tdm_result=tdm_result,
            )
            with open(tmp.name, "rb") as f:
                st.download_button(
                    "Download Official PDF Summary",
                    f.read(),
                    file_name=f"Clinical_PK_Report_Pt_{age}_{sex[0].upper()}.pdf",
                    mime="application/pdf",
                )

# ============================================================
# TAB 2: Batch Cohort Screening (CSV Upload)
# ============================================================
with tab_batch:
    _section("", "Cohort screening", "batch CSV")
    st.info(
        "Batch screening computes Cockcroft-Gault renal category, pairwise DDI lookup flags, and the "
        "unified regimen review summary only. Drug-specific PK calculations and TDM are NOT executed on "
        "the batch route and are recorded under 'Not assessed' in every output row."
    )

    st.download_button(
        "Download Sample Adult Cohort CSV (4 Patients)",
        SAMPLE_BATCH_CSV,
        file_name="sample_ddi_pk_cohort.csv",
        mime="text/csv",
    )

    uploaded_file = st.file_uploader("Upload patient cohort CSV", type=["csv"])

    if uploaded_file is not None:
        csv_text = uploaded_file.getvalue().decode("utf-8")
        rows = parse_csv_text(csv_text)
        errors = validate_csv_rows(rows)

        if errors:
            st.error("Validation failed — inconsistent or invalid records quarantined before grouping:")
            for err in errors:
                st.markdown(f"- {err}")
        else:
            st.success(f"Validated {len(rows)} rows across consistent patient records. Running batch screening...")
            patients = group_by_patient(rows)
            engine = DDIEngine(DATA_PATH)
            results = [screen_patient(pid, p, engine) for pid, p in patients.items()]

            st.dataframe(results, width="stretch")
            st.caption(f"Not assessed in batch mode: {', '.join(BATCH_NOT_ASSESSED)}.")
            csv_out = results_to_csv(results)
            st.download_button(
                "Export Processed Cohort Screening Results (CSV)",
                csv_out,
                file_name="cohort_screening_results.csv",
                mime="text/csv",
            )

# ============================================================
# TAB 3: Verification & Benchmarks (Programmatic Read-Only)
# ============================================================
with tab_bench:
    _section("", "Verification and benchmarks")
    st.caption(
        "All tables below are loaded directly from repository CSV datasets (`data/`). "
        "No synthetic or clinical figures are hardcoded."
    )

    val_path = os.path.join(BASE_DIR, "data", "validation_cases.csv")
    heldout_path = os.path.join(BASE_DIR, "data", "heldout_pk_cases.csv")
    comp_path = os.path.join(BASE_DIR, "data", "heldout_comparator_scenarios.csv")

    if os.path.exists(heldout_path) and os.path.exists(comp_path):
        df_val = pd.read_csv(val_path)
        df_held = pd.read_csv(heldout_path)
        df_comp = pd.read_csv(comp_path)
        df_kb = pd.read_csv(DATA_PATH)

        in_scope_n = int((df_held["evaluation_tier"] == "IN_SCOPE_EQUATION").sum())
        boundary_n = int((df_held["evaluation_tier"] == "BOUNDARY_DIVERGENCE").sum())
        abstain_n = int((df_held["evaluation_tier"] == "UNSUPPORTED_POPULATION_GATE").sum())

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Dev/Reg Cases (Bauer)", f"{int((df_val['status'] == 'INCLUDED').sum())} included / {len(df_val)} total")
        m2.metric("Held-Out Bauer Cases", f"{in_scope_n} in-scope | {boundary_n} boundary | {abstain_n} gate")
        m3.metric("Comparator Scenarios", f"{len(df_comp)} scenarios")
        m4.metric("DDI Knowledge Base", f"{len(df_kb)} pairs ({df_kb['reviewer_signoff'].iloc[0]})")

        st.markdown("###### 1. Held-Out 4-Drug Bauer Benchmark Cases (`data/heldout_pk_cases.csv`)")
        st.dataframe(
            df_held[["case_id", "evaluation_tier", "drug", "endpoint_metric", "reported_value", "expected_outcome", "source_chapter_page"]],
            width="stretch",
        )

        st.markdown("###### 2. Literature-Audited 6-Pair DDI Knowledge Base (`data/ddi_knowledge_base.csv`)")
        st.dataframe(
            df_kb[["pair_id", "drug_a", "drug_b", "interaction_present", "interaction_category", "severity", "reviewer_signoff", "last_verified"]],
            width="stretch",
        )

        st.markdown("###### 3. Multi-Domain Comparator Scenarios (`data/heldout_comparator_scenarios.csv`)")
        st.dataframe(
            df_comp[["scenario_id", "task_category", "drugs", "ref_expected_decision", "description"]],
            width="stretch",
        )
    else:
        st.warning("Benchmark CSV files not found under data/.")

st.markdown(
    '<div class="foot">Educational four-drug PK and DDI prototype, Government College University Faisalabad. '
    'Deterministic equations from Bauer (2nd ed.) and Richens and Dunlop (1975). Not clinically validated. '
    'MIT licence. <a href="https://github.com/abdullah-pharmd/DDI-Tool">Source code and tests</a>.</div>',
    unsafe_allow_html=True,
)
