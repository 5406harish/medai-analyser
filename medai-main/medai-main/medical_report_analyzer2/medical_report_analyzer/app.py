"""
app.py  —  MedAnalyze AI  v3.1
Medical Report Analyzer — Professional Streamlit UI
Tech stack: Python + Streamlit only.
"""

import json
import logging
import time
import re
from datetime import datetime

import streamlit as st
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

from backend.auth import register_user, verify_user

from backend.extractor import extract_text, ExtractionError
from backend.groq_client import (
    explain_report, answer_question,
    extract_lab_values, extract_patient_details,
    generate_doctor_prep,
    SUPPORTED_LANGUAGES, DEFAULT_MODEL, FALLBACK_MODEL,
)
from backend.pdf_export import generate_download

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("medical_report_analyzer")

st.set_page_config(
    page_title="MedAnalyze AI",
    page_icon="🩺",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ─────────────────────────────────────────────────────────────────────────────
# Medical Terms Knowledge Base
# ─────────────────────────────────────────────────────────────────────────────
MEDICAL_TERMS_DB = {
    "hemoglobin": {"name": "Hemoglobin (Hb)", "icon": "🩸",
        "description": "A protein in red blood cells that carries oxygen from your lungs to the rest of your body.",
        "normal": "Men: 13–17 g/dL | Women: 12–15 g/dL",
        "high_means": ["Dehydration", "Polycythemia vera", "Lung disease", "High altitude"],
        "low_means": ["Anemia (iron/B12/folate deficiency)", "Blood loss", "Chronic kidney disease", "Bone marrow issues"],
    },
    "wbc": {"name": "White Blood Cells (WBC)", "icon": "🛡️",
        "description": "Immune cells that fight infection. Abnormal counts signal immune system changes.",
        "normal": "4,000–11,000 cells/μL",
        "high_means": ["Bacterial infection", "Leukemia", "Inflammation", "Stress response"],
        "low_means": ["Viral infection", "Bone marrow suppression", "Autoimmune disorders"],
    },
    "rbc": {"name": "Red Blood Cells (RBC)", "icon": "🔴",
        "description": "Cells that carry oxygen via hemoglobin throughout the body.",
        "normal": "Men: 4.5–5.9 M/μL | Women: 4.1–5.1 M/μL",
        "high_means": ["Dehydration", "Polycythemia", "Smoking"],
        "low_means": ["Anemia", "Bleeding", "Nutritional deficiency"],
    },
    "platelets": {"name": "Platelets (PLT)", "icon": "🩹",
        "description": "Tiny blood cells that help your blood clot after injury.",
        "normal": "150,000–400,000 /μL",
        "high_means": ["Infection", "Inflammation", "Iron deficiency anemia"],
        "low_means": ["Bleeding risk", "Immune thrombocytopenia", "Liver disease"],
    },
    "glucose": {"name": "Blood Glucose", "icon": "🍬",
        "description": "Measures blood sugar level. Primary test for diabetes screening.",
        "normal": "Fasting: 70–100 mg/dL | Random: <140 mg/dL",
        "high_means": ["Diabetes mellitus", "Pre-diabetes", "Pancreatitis"],
        "low_means": ["Hypoglycemia", "Insulin overdose", "Prolonged fasting"],
    },
    "creatinine": {"name": "Creatinine", "icon": "🫘",
        "description": "A kidney waste product. Elevated levels suggest reduced kidney function.",
        "normal": "Men: 0.7–1.3 mg/dL | Women: 0.6–1.1 mg/dL",
        "high_means": ["Kidney disease or failure", "Dehydration", "Muscle breakdown"],
        "low_means": ["Low muscle mass", "Malnutrition", "Pregnancy"],
    },
    "bun": {"name": "Blood Urea Nitrogen (BUN)", "icon": "♻️",
        "description": "Nitrogen in urea — a kidney waste product reflecting hydration and kidney function.",
        "normal": "7–20 mg/dL",
        "high_means": ["Kidney disease", "Dehydration", "High protein intake"],
        "low_means": ["Malnutrition", "Liver failure", "Overhydration"],
    },
    "sodium": {"name": "Sodium (Na⁺)", "icon": "🧂",
        "description": "Electrolyte that regulates fluid balance, nerve signals, and muscle function.",
        "normal": "136–145 mEq/L",
        "high_means": ["Dehydration", "Diabetes insipidus"],
        "low_means": ["Overhydration", "Heart/kidney failure", "SIADH"],
    },
    "potassium": {"name": "Potassium (K⁺)", "icon": "⚡",
        "description": "Electrolyte essential for heart rhythm and muscle function. Both extremes are dangerous.",
        "normal": "3.5–5.0 mEq/L",
        "high_means": ["Kidney failure", "Acidosis", "Certain medications"],
        "low_means": ["Diuretics", "Vomiting/diarrhea", "Heart rhythm risk"],
    },
    "cholesterol": {"name": "Total Cholesterol", "icon": "💛",
        "description": "Fat in blood. High levels increase risk of heart disease and stroke.",
        "normal": "Desirable: <200 mg/dL | Borderline: 200–239 | High: ≥240",
        "high_means": ["Heart disease risk", "Familial hypercholesterolemia"],
        "low_means": ["Rare — may indicate malnutrition or thyroid overactivity"],
    },
    "ldl": {"name": "LDL Cholesterol ('Bad')", "icon": "❤️‍🔥",
        "description": "'Bad' cholesterol that builds up in artery walls, causing blockages.",
        "normal": "Optimal: <100 mg/dL | Borderline High: 130–159",
        "high_means": ["High cardiovascular risk", "Atherosclerosis"],
        "low_means": ["Generally not concerning"],
    },
    "hdl": {"name": "HDL Cholesterol ('Good')", "icon": "💚",
        "description": "'Good' cholesterol that removes LDL from arteries. Higher is better.",
        "normal": "Men: >40 mg/dL | Women: >50 mg/dL | Optimal: >60",
        "high_means": ["Protective — reduces heart disease risk"],
        "low_means": ["Increased cardiovascular risk", "Sedentary lifestyle", "Smoking"],
    },
    "triglycerides": {"name": "Triglycerides", "icon": "🧈",
        "description": "Fat in blood. High levels linked to heart disease, especially with low HDL.",
        "normal": "Normal: <150 mg/dL | High: 200–499",
        "high_means": ["Obesity", "Uncontrolled diabetes", "Excess alcohol"],
        "low_means": ["Rare; usually not clinically significant"],
    },
    "hba1c": {"name": "HbA1c (Glycated Hemoglobin)", "icon": "📊",
        "description": "Average blood sugar over 2–3 months. Key diabetes diagnostic test.",
        "normal": "Normal: <5.7% | Pre-diabetes: 5.7–6.4% | Diabetes: ≥6.5%",
        "high_means": ["Poorly controlled diabetes", "Higher complication risk"],
        "low_means": ["Excellent blood sugar control"],
    },
    "tsh": {"name": "TSH (Thyroid Stimulating Hormone)", "icon": "🦋",
        "description": "Controls thyroid hormone production. Primary screening test for thyroid.",
        "normal": "0.4–4.0 mIU/L",
        "high_means": ["Hypothyroidism (underactive)", "Fatigue, weight gain"],
        "low_means": ["Hyperthyroidism (overactive)", "Weight loss, rapid heartbeat"],
    },
    "alt": {"name": "ALT (Liver Enzyme)", "icon": "🫀",
        "description": "Enzyme primarily in the liver. Elevated levels suggest liver damage.",
        "normal": "7–56 U/L",
        "high_means": ["Hepatitis", "Fatty liver", "Alcohol use", "Medications"],
        "low_means": ["Generally not significant"],
    },
    "ast": {"name": "AST (Liver/Heart Enzyme)", "icon": "🫀",
        "description": "Enzyme in liver, heart, and muscles. Used with ALT to assess liver health.",
        "normal": "10–40 U/L",
        "high_means": ["Liver disease", "Heart attack", "Muscle injury"],
        "low_means": ["Generally not significant"],
    },
}

ORGAN_SYSTEMS_CONFIG = {
    "Endocrine": {
        "name": "Endocrine System (Thyroid)",
        "tests": ["tsh"],
        "icon": "🦋",
        "desc": "Regulates metabolism, growth, and energy levels via hormones.",
        "color": "#a855f7",
        "svg_node": """
        <!-- Endocrine Node -->
        <circle cx="80" cy="42" r="5" fill="{color}" style="filter:drop-shadow(0 0 4px {color});" />
        <circle cx="80" cy="42" r="9" fill="none" stroke="{color}" stroke-width="1" opacity="0.6">
            <animate attributeName="r" values="5;12;5" dur="2.5s" repeatCount="indefinite"/>
            <animate attributeName="opacity" values="0.7;0;0.7" dur="2.5s" repeatCount="indefinite"/>
        </circle>
        """
    },
    "Cardiovascular": {
        "name": "Cardiovascular System (Heart & Vessels)",
        "tests": ["cholesterol", "ldl", "hdl", "triglycerides"],
        "icon": "🫀",
        "desc": "Transports oxygen and nutrients; high lipids increase risk.",
        "color": "#ef4444",
        "svg_node": """
        <!-- Cardiovascular Node -->
        <circle cx="75" cy="70" r="5" fill="{color}" style="filter:drop-shadow(0 0 4px {color});" />
        <circle cx="75" cy="70" r="9" fill="none" stroke="{color}" stroke-width="1" opacity="0.6">
            <animate attributeName="r" values="5;12;5" dur="2.2s" repeatCount="indefinite"/>
            <animate attributeName="opacity" values="0.7;0;0.7" dur="2.2s" repeatCount="indefinite"/>
        </circle>
        """
    },
    "Hepatic": {
        "name": "Hepatic System (Liver)",
        "tests": ["alt", "ast"],
        "icon": "🛡️",
        "desc": "Metabolizes nutrients, filters toxins, and builds vital proteins.",
        "color": "#10b981",
        "svg_node": """
        <!-- Hepatic Node -->
        <circle cx="72" cy="85" r="5" fill="{color}" style="filter:drop-shadow(0 0 4px {color});" />
        <circle cx="72" cy="85" r="9" fill="none" stroke="{color}" stroke-width="1" opacity="0.6">
            <animate attributeName="r" values="5;12;5" dur="2.4s" repeatCount="indefinite"/>
            <animate attributeName="opacity" values="0.7;0;0.7" dur="2.4s" repeatCount="indefinite"/>
        </circle>
        """
    },
    "Metabolic": {
        "name": "Metabolic System (Pancreas & Sugar)",
        "tests": ["glucose", "hba1c"],
        "icon": "⚡",
        "desc": "Regulates blood glucose levels and cellular energy conversion.",
        "color": "#f59e0b",
        "svg_node": """
        <!-- Metabolic Node -->
        <circle cx="80" cy="94" r="5" fill="{color}" style="filter:drop-shadow(0 0 4px {color});" />
        <circle cx="80" cy="94" r="9" fill="none" stroke="{color}" stroke-width="1" opacity="0.6">
            <animate attributeName="r" values="5;12;5" dur="2.1s" repeatCount="indefinite"/>
            <animate attributeName="opacity" values="0.7;0;0.7" dur="2.1s" repeatCount="indefinite"/>
        </circle>
        """
    },
    "Renal": {
        "name": "Renal System (Kidneys)",
        "tests": ["creatinine", "bun", "sodium", "potassium"],
        "icon": "🫘",
        "desc": "Filters metabolic waste and maintains fluid/electrolyte balance.",
        "color": "#6366f1",
        "svg_node": """
        <!-- Renal Nodes (Dual) -->
        <circle cx="72" cy="105" r="4.5" fill="{color}" style="filter:drop-shadow(0 0 3px {color});" />
        <circle cx="88" cy="105" r="4.5" fill="{color}" style="filter:drop-shadow(0 0 3px {color});" />
        <circle cx="72" cy="105" r="8" fill="none" stroke="{color}" stroke-width="0.8" opacity="0.5">
            <animate attributeName="r" values="4.5;10;4.5" dur="2.6s" repeatCount="indefinite"/>
            <animate attributeName="opacity" values="0.6;0;0.6" dur="2.6s" repeatCount="indefinite"/>
        </circle>
        <circle cx="88" cy="105" r="8" fill="none" stroke="{color}" stroke-width="0.8" opacity="0.5">
            <animate attributeName="r" values="4.5;10;4.5" dur="2.6s" repeatCount="indefinite"/>
            <animate attributeName="opacity" values="0.6;0;0.6" dur="2.6s" repeatCount="indefinite"/>
        </circle>
        """
    },
    "Hematologic": {
        "name": "Hematologic & Immune System (Blood)",
        "tests": ["hemoglobin", "rbc", "wbc", "platelets"],
        "icon": "🩸",
        "desc": "Transports oxygen, fights infections, and regulates clotting.",
        "color": "#ec4899",
        "svg_node": """
        <!-- Hematologic Node -->
        <circle cx="45" cy="90" r="5" fill="{color}" style="filter:drop-shadow(0 0 4px {color});" />
        <circle cx="45" cy="90" r="9" fill="none" stroke="{color}" stroke-width="1" opacity="0.6">
            <animate attributeName="r" values="5;12;5" dur="2.3s" repeatCount="indefinite"/>
            <animate attributeName="opacity" values="0.7;0;0.7" dur="2.3s" repeatCount="indefinite"/>
        </circle>
        """
    }
}


def compute_organ_health(labs):
    results = {}
    if not labs:
        for sys_key in ORGAN_SYSTEMS_CONFIG:
            results[sys_key] = {"score": None, "status": "Not Tested", "color": "rgba(255,255,255,0.15)", "tests": []}
        return results

    for sys_key, sys_data in ORGAN_SYSTEMS_CONFIG.items():
        sys_tests = sys_data["tests"]
        scores = []
        contrib_tests = []
        for lab in labs:
            test_name = lab.get("test", "").lower().strip()
            matches = False
            for t_ref in sys_tests:
                if t_ref in test_name:
                    matches = True
                    break
            
            if matches:
                num = lab.get("numeric")
                nl, nh = lab.get("normal_low"), lab.get("normal_high")
                icon, lbl, rcls, tcls = determine_lab_status(num, nl, nh)
                
                score = 100
                if lbl in ["Low", "High"]:
                    score = 20
                elif lbl in ["Borderline Low", "Borderline High"]:
                    score = 60
                
                scores.append(score)
                contrib_tests.append(f"{lab.get('test')} ({lab.get('value')})")
        
        if scores:
            avg_score = round(sum(scores) / len(scores))
            if avg_score >= 70:
                status = "Optimal"
                color = "#10b981"
            elif avg_score >= 45:
                status = "Borderline"
                color = "#f59e0b"
            else:
                status = "Attention Required"
                color = "#ef4444"
        else:
            avg_score = None
            status = "Not Tested"
            color = "rgba(255,255,255,0.18)"
            
        results[sys_key] = {
            "score": avg_score,
            "status": status,
            "color": color,
            "tests": contrib_tests
        }
    return results


def render_body_svg(organ_health):
    svg_nodes_str = ""
    for sys_key, sys_data in ORGAN_SYSTEMS_CONFIG.items():
        color = organ_health[sys_key]["color"]
        node_svg = sys_data["svg_node"].format(color=color)
        svg_nodes_str += node_svg
        
    svg_template = f"""
    <div style="display:flex;justify-content:center;align-items:center;background:rgba(255,255,255,0.01);
                border:1px solid rgba(255,255,255,0.05);border-radius:14px;padding:1.5rem 0.5rem;
                box-shadow:inset 0 0 20px rgba(0,0,0,0.3);position:relative;height:100%;">
        <div style="position:absolute;top:10px;left:12px;font-size:0.6rem;text-transform:uppercase;color:#475569;letter-spacing:1px;font-weight:700;">
            🧬 Biometric Silhouette
        </div>
        <svg width="180" height="260" viewBox="0 0 160 240" style="background:transparent;">
            <defs>
                <filter id="glow" x="-20%" y="-20%" width="140%" height="140%">
                    <feGaussianBlur stdDeviation="3" result="blur" />
                    <feComposite in="SourceGraphic" in2="blur" operator="over" />
                </filter>
            </defs>
            <circle cx="80" cy="24" r="11" fill="rgba(255,255,255,0.02)" stroke="rgba(255,255,255,0.14)" stroke-width="1" />
            <line x1="80" y1="36" x2="80" y2="128" stroke="rgba(255,255,255,0.08)" stroke-width="1" stroke-dasharray="2,3" />
            <line x1="80" y1="35" x2="80" y2="39" stroke="rgba(255,255,255,0.14)" stroke-width="1" />
            <path d="M 58,42 L 102,42 L 95,110 L 65,110 Z" fill="rgba(255,255,255,0.015)" stroke="rgba(255,255,255,0.14)" stroke-width="1" stroke-linejoin="round" />
            <path d="M 65,112 L 95,112 L 90,132 L 70,132 Z" fill="rgba(255,255,255,0.01)" stroke="rgba(255,255,255,0.1)" stroke-width="1" />
            <line x1="56" y1="44" x2="38" y2="105" stroke="rgba(255,255,255,0.12)" stroke-width="1" stroke-linecap="round" />
            <line x1="104" y1="44" x2="122" y2="105" stroke="rgba(255,255,255,0.12)" stroke-width="1" stroke-linecap="round" />
            <line x1="72" y1="132" x2="68" y2="210" stroke="rgba(255,255,255,0.12)" stroke-width="1" stroke-linecap="round" />
            <line x1="88" y1="132" x2="92" y2="210" stroke="rgba(255,255,255,0.12)" stroke-width="1" stroke-linecap="round" />
            {svg_nodes_str}
        </svg>
    </div>
    """
    return svg_template.strip()


def render_organ_cards(organ_health):
    html = '<div class="organ-grid">'
    for sys_key, sys_data in ORGAN_SYSTEMS_CONFIG.items():
        oh = organ_health[sys_key]
        name = sys_data["name"]
        icon = sys_data["icon"]
        desc = sys_data["desc"]
        color = oh["color"]
        status = oh["status"]
        score_val = oh["score"]
        
        score_text = f"{score_val}%" if score_val is not None else "N/A"
        badge_style = f"background: {color}15; border: 1px solid {color}30; color: {color};"
        contrib_str = "Contributing tests: " + ", ".join(oh["tests"]) if oh["tests"] else "No related tests in report"
        
        html += f"""
        <div class="organ-card">
            <div class="organ-icon-wrap" style="background: {color}12; border: 1px solid {color}25; color: {color};">
                {icon}
            </div>
            <div class="organ-details">
                <div class="organ-name">{name}</div>
                <div class="organ-desc" title="{desc}">{desc}</div>
                <div class="organ-contrib" title="{contrib_str}">{contrib_str}</div>
            </div>
            <div class="organ-score-badge" style="{badge_style}">
                {status} ({score_text})
            </div>
        </div>
        """
    html += '</div>'
    return html.strip()


# ─────────────────────────────────────────────────────────────────────────────
# CSS
# ─────────────────────────────────────────────────────────────────────────────
def inject_css():
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap');

    html, body, [data-testid="stApp"] {
        background: linear-gradient(135deg, #080c17 0%, #0c1222 50%, #070d1c 100%);
        font-family: 'Inter', sans-serif; color: #e2e8f0; min-height: 100vh;
    }
    [data-testid="stApp"]::before {
        content: ''; position: fixed; inset: 0; pointer-events: none; z-index: 0;
        background:
            radial-gradient(ellipse at 15% 40%, rgba(0,212,255,0.04) 0%, transparent 55%),
            radial-gradient(ellipse at 85% 15%, rgba(99,102,241,0.04) 0%, transparent 55%),
            radial-gradient(ellipse at 55% 85%, rgba(16,185,129,0.03) 0%, transparent 55%);
    }
    [data-testid="stSidebar"] {
        background: linear-gradient(180deg, #0c1222 0%, #091019 100%) !important;
        border-right: 1px solid rgba(0,212,255,0.1) !important;
    }
    #MainMenu, footer, header { visibility: hidden; }
    [data-testid="stDecoration"] { display: none; }
    .main .block-container { padding: 1.25rem 2.25rem 2rem; max-width: 1280px; }

    /* ── Glass card ── */
    .gc {
        background: rgba(255,255,255,0.028);
        border: 1px solid rgba(255,255,255,0.07);
        border-radius: 14px;
        padding: 1.25rem 1.5rem;
        margin-bottom: 0;
        box-shadow: 0 2px 20px rgba(0,0,0,.25);
        transition: border-color .25s, box-shadow .25s;
    }
    .gc:hover { border-color: rgba(0,212,255,0.16); box-shadow: 0 4px 28px rgba(0,0,0,.35); }
    .gc-teal  { border-color: rgba(0,212,255,0.14) !important; }
    .gc-green { border-color: rgba(16,185,129,0.14) !important; }

    /* ── Section header ── */
    .sec-header {
        display: flex; align-items: center; gap: 10px;
        margin-bottom: 1rem; padding-bottom: .6rem;
        border-bottom: 1px solid rgba(255,255,255,0.06);
    }
    .sec-icon {
        width: 32px; height: 32px; border-radius: 8px;
        display: flex; align-items: center; justify-content: center;
        font-size: .9rem; flex-shrink: 0;
    }
    .sec-icon-teal  { background: rgba(0,212,255,0.12); }
    .sec-icon-green { background: rgba(16,185,129,0.12); }
    .sec-icon-amber { background: rgba(245,158,11,0.12); }
    .sec-icon-purple{ background: rgba(99,102,241,0.12); }
    .sec-title { font-size: .95rem; font-weight: 700; color: #e2e8f0; }
    .sec-sub   { font-size: .75rem; color: #475569; margin-top: 1px; }
    .sec-num   {
        margin-left: auto; font-size: .65rem; font-weight: 700;
        color: #334155; text-transform: uppercase; letter-spacing: 1px;
        background: rgba(255,255,255,0.04); border: 1px solid rgba(255,255,255,0.06);
        border-radius: 20px; padding: 2px 8px;
    }

    /* ── Hero ── */
    .hero {
        background: linear-gradient(120deg, rgba(0,212,255,0.07), rgba(99,102,241,0.07), rgba(16,185,129,0.05));
        border: 1px solid rgba(0,212,255,0.13); border-radius: 18px;
        padding: 1.5rem 2rem; margin-bottom: 1.25rem; position: relative; overflow: hidden;
    }
    .hero::after {
        content: ''; position: absolute; top: -60%; right: -5%; width: 280px; height: 280px;
        background: radial-gradient(circle, rgba(0,212,255,0.05), transparent 70%);
        border-radius: 50%; animation: hglow 5s ease-in-out infinite;
    }
    @keyframes hglow { 0%,100%{transform:scale(1);opacity:.5} 50%{transform:scale(1.2);opacity:1} }
    .hero-title {
        font-size: 1.9rem; font-weight: 800; letter-spacing: -.5px;
        background: linear-gradient(135deg, #00d4ff, #6366f1, #10b981);
        -webkit-background-clip: text; -webkit-text-fill-color: transparent; background-clip: text;
        margin: 0; line-height: 1.15;
    }
    .hero-sub { color: #64748b; font-size: .88rem; margin-top: .3rem; }
    .pill {
        display: inline-flex; align-items: center; gap: 4px;
        background: rgba(0,212,255,0.08); border: 1px solid rgba(0,212,255,0.2);
        border-radius: 20px; padding: 2px 9px; font-size: .68rem;
        color: #00d4ff; font-weight: 500; margin: .5rem .3rem 0 0;
    }

    /* ── Step bar ── */
    .stepbar {
        display: flex; align-items: center;
        background: rgba(255,255,255,0.018); border: 1px solid rgba(255,255,255,0.05);
        border-radius: 10px; padding: .55rem 1rem; margin-bottom: 1.1rem;
    }
    .step { display: flex; align-items: center; gap: 6px; flex: 1; font-size: .73rem; font-weight: 500; color: #334155; }
    .step.active { color: #00d4ff; }
    .step.done   { color: #10b981; }
    .sdot { width: 20px; height: 20px; border-radius: 50%; border: 2px solid #1e293b;
             display: flex; align-items: center; justify-content: center; font-size: .62rem; font-weight: 700; flex-shrink: 0; }
    .sdot.active { border-color: #00d4ff; color: #00d4ff; background: rgba(0,212,255,0.1); }
    .sdot.done   { border-color: #10b981; background: #10b981; color: #fff; }
    .sconn { flex: .5; height: 1px; background: #1a2436; }
    .sconn.done { background: linear-gradient(90deg, #10b981, #00d4ff); }

    /* ── Metric cards ── */
    .metrics { display: grid; grid-template-columns: repeat(4,1fr); gap: .6rem; }
    .mc {
        background: rgba(255,255,255,0.025); border: 1px solid rgba(255,255,255,0.06);
        border-radius: 10px; padding: .8rem .9rem; text-align: center; transition: all .2s;
    }
    .mc:hover { border-color: rgba(0,212,255,0.18); transform: translateY(-2px); }
    .mv { font-size: 1.3rem; font-weight: 700; color: #00d4ff; line-height: 1; }
    .ml { font-size: .65rem; color: #475569; margin-top: .25rem; text-transform: uppercase; letter-spacing: .8px; }

    /* ── Patient card ── */
    .pt-card {
        background: rgba(0,212,255,0.04); border: 1px solid rgba(0,212,255,0.12);
        border-radius: 12px; padding: 1rem 1.15rem;
    }
    .pt-name { font-size: 1rem; font-weight: 700; color: #e2e8f0; margin-bottom: .55rem; }
    .pt-row { display: flex; gap: .5rem; margin-bottom: .22rem; font-size: .78rem; }
    .pt-lbl { color: #475569; min-width: 82px; font-weight: 500; }
    .pt-val { color: #94a3b8; }

    /* ── Badge ── */
    .bl { display: inline-flex; align-items: center; gap: 5px; background: rgba(16,185,129,0.1);
          border: 1px solid rgba(16,185,129,0.25); color: #10b981; border-radius: 20px;
          padding: 3px 10px; font-size: .73rem; font-weight: 600; }
    .bl::before { content:'●'; animation: blink 1.5s infinite; }
    @keyframes blink { 0%,100%{opacity:1} 50%{opacity:.25} }
    .boff { display: inline-flex; align-items: center; gap: 5px; background: rgba(245,158,11,0.08);
            border: 1px solid rgba(245,158,11,0.25); color: #f59e0b; border-radius: 20px;
            padding: 3px 10px; font-size: .73rem; font-weight: 600; }

    /* ── Findings ── */
    .fc { border-radius: 8px; padding: .5rem .85rem; margin-bottom: .38rem; font-size: .84rem; }
    .fc-r { background: rgba(239,68,68,0.08); border-left: 3px solid #ef4444; color: #fca5a5; }
    .fc-y { background: rgba(245,158,11,0.07); border-left: 3px solid #f59e0b; color: #fcd34d; }
    .fc-g { background: rgba(16,185,129,0.06); border-left: 3px solid #10b981; color: #6ee7b7; }

    /* ── Gauge ── */
    .gw { display: flex; flex-direction: column; align-items: center; padding: .9rem 0 .5rem; }
    .gl { font-size: .65rem; text-transform: uppercase; letter-spacing: 1px; color: #475569; margin-top: .25rem; }

    /* ── Structured cards ── */
    .sc { background: rgba(255,255,255,0.022); border: 1px solid rgba(255,255,255,0.06);
          border-radius: 11px; padding: .9rem 1.1rem; margin-bottom: .6rem; transition: border-color .2s; }
    .sc:hover { border-color: rgba(0,212,255,0.16); }
    .sc-t { font-size: .68rem; font-weight: 700; text-transform: uppercase; letter-spacing: .9px; margin-bottom: .45rem; }
    .sc-s .sc-t { color: #00d4ff; } .sc-a .sc-t { color: #f59e0b; } .sc-n .sc-t { color: #10b981; }
    .sc-b { font-size: .84rem; line-height: 1.7; color: #94a3b8; }

    /* ── Lab table ── */
    .lt { width: 100%; border-collapse: collapse; font-size: .82rem; }
    .lt th { text-align: left; padding: .5rem .8rem; color: #334155; font-size: .65rem;
             text-transform: uppercase; letter-spacing: .8px; border-bottom: 1px solid rgba(255,255,255,0.06); }
    .lt td { padding: .5rem .8rem; border-bottom: 1px solid rgba(255,255,255,0.03); vertical-align: middle; }
    .lr-n td { background: rgba(16,185,129,0.03); }
    .lr-w td { background: rgba(245,158,11,0.04); }
    .lr-c td { background: rgba(239,68,68,0.05); }
    .tn { font-weight: 600; color: #cbd5e1; }
    .tv { font-family: 'JetBrains Mono', monospace; color: #00d4ff; font-weight: 500; font-size: .8rem; }
    .tr { color: #475569; font-size: .75rem; }
    .sn { color: #10b981; font-weight: 600; font-size: .78rem; }
    .sw { color: #f59e0b; font-weight: 600; font-size: .78rem; }
    .sc2{ color: #ef4444; font-weight: 600; font-size: .78rem; }
    .su { color: #334155; font-size: .78rem; }
    .tu { color:#ef4444;font-size:.75rem;font-weight:600; }
    .td2{ color:#10b981;font-size:.75rem;font-weight:600; }
    .ts { color:#475569;font-size:.75rem; }
    .tn2{ color:#6366f1;font-size:.72rem; }

    /* ── Terms ── */
    .term-card { background: rgba(99,102,241,0.05); border: 1px solid rgba(99,102,241,0.14); border-radius: 12px; padding: 1rem 1.2rem; }
    .term-name { font-size: 1rem; font-weight: 700; color: #e2e8f0; margin-bottom: .3rem; }
    .term-desc { font-size: .83rem; color: #64748b; line-height: 1.65; margin-bottom: .65rem; }
    .term-norm { font-size: .8rem; color: #10b981; font-weight: 500; margin-bottom: .65rem; }
    .term-grid { display: grid; grid-template-columns: 1fr 1fr; gap: .9rem; }
    .term-ht { font-size: .67rem; font-weight: 700; text-transform: uppercase; letter-spacing: .9px; margin-bottom: .3rem; }
    .th-r .term-ht { color: #ef4444; } .th-b .term-ht { color: #3b82f6; }
    .term-ul { list-style: none; padding: 0; margin: 0; }
    .term-ul li { font-size: .8rem; color: #94a3b8; padding: .18rem 0 .18rem 1rem; position: relative; }
    .term-ul li::before { content: '•'; position: absolute; left: 0; color: #334155; }

    /* ── Divider for Ask AI ── */
    .ai-divider {
        display: flex; align-items: center; gap: 1rem;
        margin: 2rem 0 1.25rem; padding: 0;
    }
    .ai-divider-line { flex: 1; height: 1px; background: linear-gradient(90deg, transparent, rgba(99,102,241,0.4), transparent); }
    .ai-divider-label {
        display: flex; align-items: center; gap: 8px;
        background: rgba(99,102,241,0.1); border: 1px solid rgba(99,102,241,0.25);
        border-radius: 20px; padding: 5px 16px; font-size: .78rem;
        color: #a5b4fc; font-weight: 600; letter-spacing: .3px; white-space: nowrap;
    }

    /* ── Ask AI container ── */
    .ai-zone {
        background: rgba(99,102,241,0.04);
        border: 1px solid rgba(99,102,241,0.18);
        border-radius: 16px; padding: 1.4rem 1.5rem;
    }

    /* ── Chat ── */
    .chat-wrap { display: flex; flex-direction: column; gap: .55rem; margin-bottom: .65rem; max-height: 380px; overflow-y: auto; padding-right: 4px; }
    .cb-u {
        align-self: flex-end; max-width: 80%;
        background: linear-gradient(135deg,rgba(99,102,241,0.15),rgba(0,212,255,0.1));
        border: 1px solid rgba(99,102,241,0.22); border-radius: 12px 12px 2px 12px;
        padding: .55rem .9rem; font-size: .84rem; color: #e2e8f0;
    }
    .cb-a {
        align-self: flex-start; max-width: 85%;
        background: rgba(255,255,255,0.025); border: 1px solid rgba(255,255,255,0.07);
        border-radius: 12px 12px 12px 2px;
        padding: .55rem .9rem; font-size: .84rem; color: #94a3b8; line-height: 1.65;
    }
    .cm { font-size: .63rem; color: #1e3a5f; margin-top: .2rem; }
    .cb-u .cm { text-align: right; }

    /* ── Streamlit overrides ── */
    .stButton > button {
        background: linear-gradient(135deg, #00d4ff, #6366f1) !important;
        color: #fff !important; border: none !important; border-radius: 9px !important;
        font-weight: 600 !important; font-family: 'Inter', sans-serif !important;
        letter-spacing: .3px !important; padding: .5rem 1.1rem !important;
        transition: all .22s !important; box-shadow: 0 4px 14px rgba(0,212,255,0.18) !important;
    }
    .stButton > button:hover { transform: translateY(-1px) !important; box-shadow: 0 6px 20px rgba(0,212,255,0.3) !important; }
    .stButton > button:disabled { background: rgba(255,255,255,0.07) !important; color: #334155 !important; box-shadow: none !important; transform: none !important; }
    .stDownloadButton > button {
        background: linear-gradient(135deg, #10b981, #059669) !important;
        color: #fff !important; border: none !important; border-radius: 9px !important;
        font-weight: 600 !important; box-shadow: 0 4px 14px rgba(16,185,129,0.2) !important;
    }
    div[data-testid="stFileUploader"] {
        background: rgba(255,255,255,0.02) !important;
        border: 2px dashed rgba(0,212,255,0.18) !important; border-radius: 12px !important;
    }
    div[data-testid="stFileUploader"]:hover { border-color: rgba(0,212,255,0.4) !important; }
    div[data-baseweb="select"] > div { background: rgba(255,255,255,0.04) !important; border: 1px solid rgba(255,255,255,0.09) !important; border-radius: 9px !important; }
    .stTextInput > div > div > input, .stTextInput > div > div {
        background: rgba(255,255,255,0.04) !important; border: 1px solid rgba(255,255,255,0.09) !important;
        border-radius: 9px !important; color: #e2e8f0 !important;
    }
    .stTextInput > div > div > input:focus { border-color: rgba(99,102,241,0.45) !important; box-shadow: 0 0 0 3px rgba(99,102,241,0.08) !important; }
    div[data-testid="stTabs"] [data-baseweb="tab-list"] {
        background: rgba(255,255,255,0.025) !important; border-radius: 9px !important;
        border: 1px solid rgba(255,255,255,0.06) !important; gap: 3px !important; padding: 3px !important;
    }
    div[data-testid="stTabs"] [data-baseweb="tab"] { border-radius: 7px !important; font-weight: 500 !important; color: #475569 !important; font-size: .8rem !important; }
    div[data-testid="stTabs"] [aria-selected="true"] { background: rgba(0,212,255,0.1) !important; color: #00d4ff !important; border-bottom: none !important; }
    .stExpander { border: 1px solid rgba(255,255,255,0.06) !important; border-radius: 11px !important; background: rgba(255,255,255,0.018) !important; }
    .stSlider > div > div { color: #00d4ff !important; }
    div[data-testid="stAlert"] { border-radius: 11px !important; border: none !important; }
    ::-webkit-scrollbar { width: 4px; }
    ::-webkit-scrollbar-track { background: transparent; }
    ::-webkit-scrollbar-thumb { background: rgba(0,212,255,0.18); border-radius: 10px; }

    /* ── Organ health CSS ── */
    .organ-grid {
        display: grid;
        grid-template-columns: repeat(2, 1fr);
        gap: 0.65rem;
    }
    @media (max-width: 768px) {
        .organ-grid {
            grid-template-columns: 1fr;
        }
    }
    .organ-card {
        background: rgba(255,255,255,0.022);
        border: 1px solid rgba(255,255,255,0.06);
        border-radius: 12px;
        padding: 0.85rem 1rem;
        display: flex;
        align-items: center;
        gap: 12px;
        transition: all 0.2s;
    }
    .organ-card:hover {
        border-color: rgba(0,212,255,0.16);
        transform: translateY(-1px);
        box-shadow: 0 4px 15px rgba(0,0,0,0.15);
    }
    .organ-icon-wrap {
        width: 38px;
        height: 38px;
        border-radius: 10px;
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: 1.15rem;
        flex-shrink: 0;
    }
    .organ-details {
        flex: 1;
        min-width: 0;
    }
    .organ-name {
        font-weight: 600;
        font-size: 0.85rem;
        color: #cbd5e1;
    }
    .organ-desc {
        font-size: 0.68rem;
        color: #475569;
        margin-top: 1px;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .organ-contrib {
        font-size: 0.62rem;
        color: #334155;
        margin-top: 2px;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
    .organ-score-badge {
        padding: 3px 8px;
        border-radius: 20px;
        font-size: 0.68rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.5px;
        flex-shrink: 0;
    }
    </style>
    """, unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# Session State
# ─────────────────────────────────────────────────────────────────────────────
def init_session_state():
    defaults = {
        "authenticated": False, "username": None, "auth_mode": "login",
        "report_text": None, "explanation": None, "explanation_language": None,
        "used_live_api": None, "uploaded_filename": None,
        "report_history": [], "processing_time": None,
        "word_count": None, "char_count": None,
        "max_tokens": 1200, "selected_model": DEFAULT_MODEL,
        "active_history_index": None, "qa_chat_history": [],
        "health_score": None, "lab_values": None, "patient_details": None,
        "doctor_prep": None,
    }
    for k, v in defaults.items():
        if k not in st.session_state:
            st.session_state[k] = v


def get_api_key() -> str:
    try:
        return st.secrets["GROQ_API_KEY"]
    except Exception:
        import os
        return os.environ.get("GROQ_API_KEY", "")


def logout():
    for k in ["authenticated","username","report_text","explanation","explanation_language",
               "used_live_api","uploaded_filename","processing_time","word_count","char_count",
               "active_history_index","health_score","lab_values","patient_details","doctor_prep"]:
        st.session_state[k] = None
    st.session_state["authenticated"] = False
    st.session_state["auth_mode"] = "login"
    st.session_state["qa_chat_history"] = []


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────
def sec_header(icon, title, subtitle, color="teal", num=None):
    num_html = f'<span class="sec-num">SECTION {num}</span>' if num else ""
    st.markdown(f"""
    <div class="sec-header">
        <div class="sec-icon sec-icon-{color}">{icon}</div>
        <div><div class="sec-title">{title}</div><div class="sec-sub">{subtitle}</div></div>
        {num_html}
    </div>""", unsafe_allow_html=True)


def determine_lab_status(numeric, normal_low, normal_high):
    if numeric is None or (normal_low is None and normal_high is None):
        return "—", "—", "", "su"
    try:
        v, lo, hi = float(numeric), None, None
        if normal_low is not None: lo = float(normal_low)
        if normal_high is not None: hi = float(normal_high)
    except (TypeError, ValueError):
        return "—", "—", "", "su"
    if lo is not None and hi is not None:
        margin = (hi - lo) * 0.1
        if v < lo - margin:  return "🔴", "Low",           "lr-c", "sc2"
        if v < lo:           return "🟡", "Borderline Low",  "lr-w", "sw"
        if v > hi + margin:  return "🔴", "High",           "lr-c", "sc2"
        if v > hi:           return "🟡", "Borderline High", "lr-w", "sw"
        return "🟢", "Normal", "lr-n", "sn"
    if hi is not None: return ("🟢","Normal","lr-n","sn") if v<=hi else ("🔴","High","lr-c","sc2")
    if lo is not None: return ("🟢","Normal","lr-n","sn") if v>=lo else ("🔴","Low","lr-c","sc2")
    return "—","—","","su"


def get_trend(test_name, current_numeric):
    if len(st.session_state.report_history) < 2 or current_numeric is None:
        return None
    for entry in reversed(st.session_state.report_history[:-1]):
        for prev in (entry.get("lab_values") or []):
            if prev.get("test","").lower().strip() == test_name.lower().strip():
                pn = prev.get("numeric")
                if pn is None: continue
                try:
                    diff = float(current_numeric) - float(pn)
                    pct = (diff / float(pn)) * 100 if float(pn) != 0 else 0
                    if abs(diff) < 0.01: return ("→","Stable","ts",str(pn))
                    return ("↗",f"+{pct:.1f}%","tu",str(pn)) if diff > 0 else ("↘",f"{pct:.1f}%","td2",str(pn))
                except: return None
    return None


CRIT_RE = re.compile(r'\b(critical|very\s+high|very\s+low|severely?\s+(elevated|low|reduced)|dangerously|extremely\s+(high|low)|severe|urgent)\b', re.I)
WARN_RE = re.compile(r'\b(high|low|elevated|reduced|decreased|increased|abnormal|borderline|above\s+(normal|reference)|below\s+(normal|reference)|flag(?:ged)?|notable|concern)\b', re.I)
NORM_RE = re.compile(r'\b(normal|within\s+(normal|range)|healthy|acceptable|good|stable|satisfactory|no\s+concern)\b', re.I)

def extract_findings(text):
    cr, wa, no = [], [], []
    for s in re.split(r'(?<=[.!?])\s+|\n', text):
        s = s.strip()
        if len(s) < 20: continue
        if CRIT_RE.search(s): cr.append(s[:200])
        elif WARN_RE.search(s): wa.append(s[:200])
        elif NORM_RE.search(s): no.append(s[:200])
    return {"critical": cr[:4], "warning": wa[:5], "normal": no[:4]}


def health_score(findings):
    s = 72 - len(findings.get("critical",[])) * 14 - len(findings.get("warning",[])) * 5 + len(findings.get("normal",[])) * 4
    return max(5, min(100, s))


def parse_sections(text):
    paras = [p.strip() for p in re.split(r'\n+', text) if p.strip()]
    sk = re.compile(r'(summary|overview|result|report shows|patient|findings|blood|test)', re.I)
    ak = re.compile(r'(high|low|elevated|abnormal|above|below|flag|critical|concern|reduced|increased)', re.I)
    nk = re.compile(r'(recommend|consult|discuss|follow|doctor|physician|next step|advice|suggest|see a)', re.I)
    sp, ap, np_ = [], [], []
    for p in paras:
        if nk.search(p): np_.append(p)
        elif ak.search(p): ap.append(p)
        elif sk.search(p): sp.append(p)
        elif not sp: sp.append(p)
    return {
        "summary":  " ".join(sp[:3]) or "See the full AI explanation.",
        "abnormal": " ".join(ap[:4]) or "No specific abnormal values highlighted.",
        "nextsteps":" ".join(np_[:3]) or "Discuss this report with your healthcare provider.",
    }


# ─────────────────────────────────────────────────────────────────────────────
# Step Bar
# ─────────────────────────────────────────────────────────────────────────────
def render_step_bar(step):
    labels = ["Upload Report", "Analyze", "View Results", "Download"]
    html = '<div class="stepbar">'
    for i, lbl in enumerate(labels, 1):
        cls = "done" if step > i else ("active" if step == i else "")
        dot = "✓" if step > i else str(i)
        html += f'<div class="step {cls}"><div class="sdot {cls}">{dot}</div>{lbl}</div>'
        if i < len(labels):
            html += f'<div class="sconn {"done" if step > i else ""}"></div>'
    st.markdown(html + '</div>', unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# Gauge
# ─────────────────────────────────────────────────────────────────────────────
def render_gauge(score):
    c = "#10b981" if score >= 70 else ("#f59e0b" if score >= 45 else "#ef4444")
    lbl = "Good" if score >= 70 else ("Moderate" if score >= 45 else "Needs Review")
    tr = "rgba(16,185,129,0.12)" if score >= 70 else ("rgba(245,158,11,0.12)" if score >= 45 else "rgba(239,68,68,0.12)")
    r, cx = 48, 64
    circ = 2 * 3.14159 * r
    dash = (score / 100) * circ
    gap = circ - dash
    st.markdown(f"""
    <div class="gw">
      <svg width="128" height="128" viewBox="0 0 128 128">
        <circle cx="{cx}" cy="{cx}" r="{r}" fill="none" stroke="{tr}" stroke-width="9"/>
        <circle cx="{cx}" cy="{cx}" r="{r}" fill="none" stroke="{c}" stroke-width="9"
                stroke-linecap="round" stroke-dasharray="{dash:.1f} {gap:.1f}"
                transform="rotate(-90 {cx} {cx})"
                style="filter:drop-shadow(0 0 5px {c}80);"/>
        <text x="{cx}" y="{cx-3}" text-anchor="middle" fill="{c}" font-size="22"
              font-weight="800" font-family="Inter,sans-serif">{score}</text>
        <text x="{cx}" y="{cx+14}" text-anchor="middle" fill="#334155" font-size="9"
              font-family="Inter,sans-serif" letter-spacing="1">/ 100</text>
      </svg>
      <div style="font-size:.88rem;font-weight:700;color:{c};margin-top:-.15rem;">{lbl}</div>
      <div class="gl">Health Score</div>
    </div>""", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# Sidebar
# ─────────────────────────────────────────────────────────────────────────────
def render_sidebar(api_key):
    with st.sidebar:
        st.markdown("""
        <div style="padding:.4rem 0 1rem 0;border-bottom:1px solid rgba(0,212,255,0.1);margin-bottom:.85rem;">
            <div style="font-size:1.3rem;">🩺</div>
            <div style="font-size:.95rem;font-weight:700;color:#e2e8f0;margin-top:.2rem;">MedAnalyze AI</div>
            <div style="font-size:.68rem;color:#334155;">Medical Intelligence Platform</div>
        </div>""", unsafe_allow_html=True)

        u = st.session_state.username or "User"
        st.markdown(f"""
        <div style="background:rgba(0,212,255,0.05);border:1px solid rgba(0,212,255,0.12);
                    border-radius:10px;padding:.7rem .9rem;margin-bottom:.9rem;">
            <div style="display:flex;align-items:center;gap:.5rem;">
                <div style="width:30px;height:30px;border-radius:50%;flex-shrink:0;
                            background:linear-gradient(135deg,#00d4ff,#6366f1);
                            display:flex;align-items:center;justify-content:center;
                            font-size:.78rem;font-weight:700;color:#fff;">{u[0].upper()}</div>
                <div>
                    <div style="font-size:.82rem;font-weight:600;color:#e2e8f0;">{u}</div>
                    <div style="font-size:.66rem;color:#334155;">Active Session</div>
                </div>
            </div>
        </div>""", unsafe_allow_html=True)

        if api_key:
            st.markdown('<div class="bl" style="margin-bottom:.8rem;font-size:.7rem;"> AI Connected</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div class="boff" style="margin-bottom:.8rem;font-size:.7rem;">⚠ No API Key</div>', unsafe_allow_html=True)

        st.markdown('<div style="font-size:.65rem;text-transform:uppercase;letter-spacing:1px;color:#334155;margin-bottom:.5rem;font-weight:600;">⚙ Settings</div>', unsafe_allow_html=True)
        mo = {"llama-3.3-70b-versatile": "Llama 3.3 70B (Best)", "llama-3.1-8b-instant": "Llama 3.1 8B (Fast)"}
        sl = st.selectbox("Model", list(mo.values()), index=0 if st.session_state.selected_model == DEFAULT_MODEL else 1, key="sb_model")
        st.session_state.selected_model = [k for k, v in mo.items() if v == sl][0]
        st.session_state.max_tokens = st.slider("Response Length", 600, 2000, st.session_state.max_tokens, 100)

        st.markdown('<div style="font-size:.65rem;text-transform:uppercase;letter-spacing:1px;color:#334155;margin:.75rem 0 .5rem;font-weight:600;">📂 Report History</div>', unsafe_allow_html=True)
        if st.session_state.report_history:
            for i, entry in enumerate(reversed(st.session_state.report_history)):
                idx = len(st.session_state.report_history) - 1 - i
                fn = entry.get("filename", "Report")
                ts = entry.get("timestamp", "")
                if st.button(f"📄 {fn[:20]}{'…' if len(fn)>20 else ''}", key=f"h_{i}", use_container_width=True):
                    for k, v in [("report_text",entry["report_text"]),("explanation",entry["explanation"]),
                                  ("explanation_language",entry["language"]),("used_live_api",entry["used_live_api"]),
                                  ("uploaded_filename",entry["filename"]),("word_count",entry.get("word_count")),
                                  ("char_count",entry.get("char_count")),("processing_time",entry.get("processing_time")),
                                  ("lab_values",entry.get("lab_values")),("patient_details",entry.get("patient_details")),
                                  ("doctor_prep",entry.get("doctor_prep")),
                                  ("health_score",None),("active_history_index",idx),("qa_chat_history",[])]:
                        st.session_state[k] = v
                    st.rerun()
                st.markdown(f'<div style="font-size:.62rem;color:#1e3a5f;margin-top:-.45rem;margin-bottom:.4rem;padding-left:.2rem;">{ts} · {entry.get("language","")}</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div style="font-size:.75rem;color:#1e293b;text-align:center;padding:.5rem 0;">No reports analyzed yet</div>', unsafe_allow_html=True)

        st.markdown('<div style="border-top:1px solid rgba(255,255,255,0.05);padding-top:.8rem;margin-top:.8rem;"></div>', unsafe_allow_html=True)
        if st.button("⏻  Sign Out", use_container_width=True, key="logout_btn"):
            logout(); st.rerun()
        st.markdown('<div style="font-size:.6rem;color:#0f1a2e;text-align:center;margin-top:.5rem;">v3.1 · MedAnalyze AI</div>', unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# Login Page
# ─────────────────────────────────────────────────────────────────────────────
def render_login_page():
    _, col, _ = st.columns([1, 2, 1])
    with col:
        st.markdown("""
        <div style="text-align:center;padding:2rem 0 1.5rem;">
            <div style="font-size:3rem;">🩺</div>
            <div style="font-size:1.8rem;font-weight:800;background:linear-gradient(135deg,#00d4ff,#6366f1,#10b981);
                        -webkit-background-clip:text;-webkit-text-fill-color:transparent;background-clip:text;">
                MedAnalyze AI</div>
            <div style="font-size:.85rem;color:#334155;margin-top:.3rem;">Intelligent Medical Report Analysis Platform</div>
        </div>""", unsafe_allow_html=True)

        st.markdown('<div class="gc gc-teal">', unsafe_allow_html=True)
        tab_l, tab_s = st.tabs(["🔐  Sign In", "✨  Create Account"])
        with tab_l:
            st.markdown('<div style="height:.4rem"></div>', unsafe_allow_html=True)
            with st.form("lf"):
                u = st.text_input("Username", placeholder="Enter your username", key="lu")
                p = st.text_input("Password", type="password", placeholder="Enter your password", key="lp")
                sub = st.form_submit_button("Sign In →", use_container_width=True)
            if sub:
                if not u or not p: st.error("Enter both username and password.")
                else:
                    with st.spinner("Authenticating…"):
                        ok, msg = verify_user(u, p)
                    if ok:
                        st.session_state.authenticated = True
                        st.session_state.username = u.strip()
                        st.rerun()
                    else: st.error(f"🔒 {msg}")
        with tab_s:
            st.markdown('<div style="height:.4rem"></div>', unsafe_allow_html=True)
            with st.form("sf"):
                nu = st.text_input("Username", placeholder="Choose a username", key="su")
                ne = st.text_input("Email", placeholder="your@email.com", key="se")
                np = st.text_input("Password", type="password", placeholder="Min 6 chars with letters & numbers", key="sp")
                cp = st.text_input("Confirm Password", type="password", placeholder="Repeat password", key="sc")
                reg = st.form_submit_button("Create Account →", use_container_width=True)
            if reg:
                if np != cp: st.error("Passwords do not match.")
                else:
                    with st.spinner("Creating account…"):
                        ok, msg = register_user(nu, ne, np)
                    if ok: st.success(f"✅ {msg} Switch to Sign In.")
                    else: st.error(f"❌ {msg}")
        st.markdown('</div>', unsafe_allow_html=True)

        st.markdown("""
        <div style="display:flex;flex-wrap:wrap;justify-content:center;gap:.35rem;margin-top:1rem;">
            <span class="pill">🤖 Groq AI</span><span class="pill">🔒 Secure Auth</span>
            <span class="pill">🌍 7 Languages</span><span class="pill">📊 Lab Analysis</span>
        </div>""", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# Dashboard
# ─────────────────────────────────────────────────────────────────────────────
def render_dashboard():
    api_key = get_api_key()
    render_sidebar(api_key)

    # ── Hero ──
    st.markdown("""
    <div class="hero">
        <div class="hero-title">🩺 MedAnalyze AI</div>
        <div class="hero-sub">AI-powered medical report analysis · Instant insights in 7 languages</div>
        <div>
            <span class="pill">🤖 Groq Inference</span>
            <span class="pill">🔒 Secure Auth</span>
            <span class="pill">🧪 Lab Highlights</span>
            <span class="pill">📈 Trend Analysis</span>
            <span class="pill">📖 Term Explainer</span>
            <span class="pill">💬 Ask AI</span>
        </div>
    </div>""", unsafe_allow_html=True)

    if not api_key:
        st.warning("⚠️ No Groq API key detected. Running in offline mode. Add `GROQ_API_KEY` to `.streamlit/secrets.toml`.", icon="🔑")

    has_exp = bool(st.session_state.get("explanation"))
    has_rep = bool(st.session_state.get("report_text"))
    render_step_bar(4 if has_exp else (2 if has_rep else 1))

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # SECTION 1 — Upload
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    st.markdown('<div class="gc">', unsafe_allow_html=True)
    sec_header("📤", "Upload Medical Report", "PDF, JPEG, or PNG — up to any size", "teal", 1)

    c1, c2 = st.columns([3, 2])
    with c1:
        uploaded_file = st.file_uploader("Drop file here", type=["pdf","jpg","jpeg","png"],
                                          label_visibility="collapsed", key="fu")
        if uploaded_file:
            st.markdown(f'<div style="margin-top:.35rem;font-size:.76rem;color:#10b981;">✅ <strong>{uploaded_file.name}</strong> · {uploaded_file.size/1024:.1f} KB</div>', unsafe_allow_html=True)
        else:
            st.markdown('<div style="text-align:center;color:#1e293b;font-size:.76rem;padding:.3rem 0;">Supported: PDF · JPEG · PNG</div>', unsafe_allow_html=True)
    with c2:
        st.markdown('<div style="font-size:.78rem;color:#475569;margin-bottom:.3rem;font-weight:500;">🌍 Output Language</div>', unsafe_allow_html=True)
        language = st.selectbox("Lang", SUPPORTED_LANGUAGES, index=0, label_visibility="collapsed", key="lang_sel")
        st.markdown(f'<div style="font-size:.7rem;color:#334155;margin-top:.22rem;">Results will be explained in <strong style="color:#00d4ff">{language}</strong></div>', unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

    # Analyze button
    c_btn, _ = st.columns([2, 3])
    with c_btn:
        clicked = st.button(
            "🔍  Analyze Report" if uploaded_file else "🔍  Upload a file to begin",
            type="primary", use_container_width=True,
            disabled=uploaded_file is None, key="analyze_btn"
        )

    # ── Processing ──
    if clicked and uploaded_file is not None:
        fbytes = uploaded_file.getvalue()
        t0 = time.time()

        with st.spinner("🔬 Extracting text…"):
            try:
                rtext = extract_text(uploaded_file.name, fbytes)
                st.session_state.report_text = rtext
                st.session_state.uploaded_filename = uploaded_file.name
                st.session_state.word_count = len(rtext.split())
                st.session_state.char_count = len(rtext)
            except ExtractionError as e:
                st.session_state.report_text = None
                st.error(f"❌ {e}")

        if st.session_state.report_text:
            pc1, pc2, pc3, pc4 = st.columns(4)
            with pc1:
                with st.spinner("🤖 Generating AI explanation…"):
                    exp, live = explain_report(api_key=api_key, report_text=st.session_state.report_text,
                                               language=language, model=st.session_state.selected_model,
                                               max_tokens=st.session_state.max_tokens)
                    st.session_state.explanation = exp
                    st.session_state.explanation_language = language
                    st.session_state.used_live_api = live
            with pc2:
                with st.spinner("🧪 Extracting lab values…"):
                    labs = extract_lab_values(api_key, st.session_state.report_text, st.session_state.selected_model)
                    st.session_state.lab_values = labs
            with pc3:
                with st.spinner("👤 Extracting patient info…"):
                    pat = extract_patient_details(api_key, st.session_state.report_text, st.session_state.selected_model)
                    st.session_state.patient_details = pat
            with pc4:
                with st.spinner("🩺 Drafting doctor prep sheet…"):
                    prep = generate_doctor_prep(api_key, st.session_state.report_text, language=language, model=st.session_state.selected_model)
                    st.session_state.doctor_prep = prep

            st.session_state.processing_time = round(time.time() - t0, 1)
            st.session_state.health_score = None
            st.session_state.qa_chat_history = []

            st.session_state.report_history.append({
                "filename": uploaded_file.name, "timestamp": datetime.now().strftime("%H:%M"),
                "language": language, "report_text": st.session_state.report_text,
                "explanation": exp, "used_live_api": live,
                "word_count": st.session_state.word_count, "char_count": st.session_state.char_count,
                "processing_time": st.session_state.processing_time,
                "lab_values": labs, "patient_details": pat,
                "doctor_prep": prep,
            })
            st.rerun()

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # RESULTS
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    if not st.session_state.get("explanation"):
        return

    st.markdown('<div style="height:.25rem"></div>', unsafe_allow_html=True)

    # ── SECTION 2: Patient Overview ──
    st.markdown('<div class="gc">', unsafe_allow_html=True)
    sec_header("🏥", "Patient Overview", "Extracted patient information and report statistics", "teal", 2)

    c_pat, c_stat = st.columns([1, 2])
    with c_pat:
        det = st.session_state.patient_details or {}
        if det:
            name = det.get("name") or "—"
            fields = [("👤 Age", det.get("age")), ("⚧ Gender", det.get("gender")),
                      ("🎂 DOB", det.get("dob")), ("📅 Test Date", det.get("test_date")),
                      ("🏥 Lab", det.get("lab")), ("👨‍⚕️ Doctor", det.get("doctor")),
                      ("🔖 Report ID", det.get("report_id"))]
            rows = "".join(f'<div class="pt-row"><span class="pt-lbl">{l}</span><span class="pt-val">{v}</span></div>'
                           for l, v in fields if v and v not in ("—","null","None"))
            st.markdown(f'<div class="pt-card"><div class="pt-name">{name if name not in ("null","None") else "—"}</div>{rows}</div>',
                        unsafe_allow_html=True)
        else:
            st.markdown('<div class="pt-card" style="text-align:center;color:#1e293b;padding:1.5rem;"><div style="font-size:1.5rem;margin-bottom:.4rem;">👤</div><div style="font-size:.8rem;">Patient details not detected</div></div>',
                        unsafe_allow_html=True)

    with c_stat:
        wc = st.session_state.word_count or 0
        cc = st.session_state.char_count or 0
        pt = st.session_state.processing_time or 0
        fname = st.session_state.uploaded_filename or "—"
        ext = fname.rsplit(".", 1)[-1].upper() if "." in fname else "—"
        st.markdown(f"""
        <div class="metrics">
            <div class="mc"><div style="font-size:.9rem;margin-bottom:.2rem;">📝</div><div class="mv">{wc:,}</div><div class="ml">Words Extracted</div></div>
            <div class="mc"><div style="font-size:.9rem;margin-bottom:.2rem;">🔤</div><div class="mv">{cc:,}</div><div class="ml">Characters</div></div>
            <div class="mc"><div style="font-size:.9rem;margin-bottom:.2rem;">⚡</div><div class="mv">{pt:.1f}s</div><div class="ml">Processing Time</div></div>
            <div class="mc"><div style="font-size:.9rem;margin-bottom:.2rem;">📁</div><div class="mv">{ext}</div><div class="ml">File Format</div></div>
        </div>""", unsafe_allow_html=True)

        # Confidence badge
        if st.session_state.used_live_api:
            mdl = st.session_state.selected_model.replace("llama-","Llama ").replace("-versatile"," Versatile").replace("-instant"," Instant")
            st.markdown(f'<div style="margin-top:.75rem;"><span class="bl"> Live AI · {mdl}</span></div>', unsafe_allow_html=True)
        else:
            st.markdown('<div style="margin-top:.75rem;"><span class="boff">⚡ Offline Fallback</span></div>', unsafe_allow_html=True)

    st.markdown('</div>', unsafe_allow_html=True)

    # ── SECTION 3: Organ Health Scan & Visualizer ──
    st.markdown('<div style="height:.5rem"></div>', unsafe_allow_html=True)
    st.markdown('<div class="gc">', unsafe_allow_html=True)
    sec_header("🫁", "Organ Health Scan & Visualizer", "Anatomical schematic and dynamically assessed systems health", "teal", 3)
    
    organ_health = compute_organ_health(st.session_state.lab_values)
    
    col_svg, col_grid = st.columns([1, 2.2])
    with col_svg:
        st.html(render_body_svg(organ_health))
    with col_grid:
        st.html(render_organ_cards(organ_health))
    st.markdown('</div>', unsafe_allow_html=True)

    # ── SECTION 4: AI Analysis ──
    st.markdown('<div style="height:.5rem"></div>', unsafe_allow_html=True)
    st.markdown('<div class="gc">', unsafe_allow_html=True)
    sec_header("🤖", "AI Analysis", "Health score, explanation, structured breakdown, and key findings", "teal", 4)

    findings = extract_findings(st.session_state.explanation)
    if st.session_state.health_score is None:
        st.session_state.health_score = health_score(findings)

    c_gauge, c_tabs = st.columns([1, 4])
    with c_gauge:
        render_gauge(st.session_state.health_score)

    with c_tabs:
        t1, t2, t3, t4, t5 = st.tabs(["🤖 AI Explanation", "📑 Breakdown", "🔍 Key Findings", "🩺 Doctor Prep", "📄 Raw Text"])

        with t1:
            lang = st.session_state.explanation_language
            st.markdown(f'<div style="font-size:.75rem;color:#334155;margin-bottom:.6rem;">Language: <strong style="color:#00d4ff">{lang}</strong></div>', unsafe_allow_html=True)
            st.markdown(f'<div style="line-height:1.78;color:#94a3b8;font-size:.86rem;">{st.session_state.explanation.replace(chr(10),"<br>")}</div>', unsafe_allow_html=True)
            with st.expander("📋 Copy Raw Text"):
                st.code(st.session_state.explanation, language=None)

        with t2:
            s = parse_sections(st.session_state.explanation)
            st.markdown(f"""
            <div class="sc sc-s"><div class="sc-t">📋 Summary</div><div class="sc-b">{s['summary']}</div></div>
            <div class="sc sc-a"><div class="sc-t">⚠️ Abnormal / Notable Values</div><div class="sc-b">{s['abnormal']}</div></div>
            <div class="sc sc-n"><div class="sc-t">✅ Recommended Next Steps</div><div class="sc-b">{s['nextsteps']}</div></div>
            """, unsafe_allow_html=True)

        with t3:
            found = False
            if findings["critical"]:
                found = True
                st.markdown('<div style="font-size:.75rem;font-weight:700;color:#ef4444;margin-bottom:.3rem;">🔴 Needs Immediate Attention</div>', unsafe_allow_html=True)
                for f in findings["critical"]: st.markdown(f'<div class="fc fc-r">⚠ {f}</div>', unsafe_allow_html=True)
            if findings["warning"]:
                found = True
                st.markdown('<div style="font-size:.75rem;font-weight:700;color:#f59e0b;margin:.55rem 0 .3rem;">🟡 Notable Values</div>', unsafe_allow_html=True)
                for f in findings["warning"]: st.markdown(f'<div class="fc fc-y">• {f}</div>', unsafe_allow_html=True)
            if findings["normal"]:
                found = True
                st.markdown('<div style="font-size:.75rem;font-weight:700;color:#10b981;margin:.55rem 0 .3rem;">🟢 Normal Findings</div>', unsafe_allow_html=True)
                for f in findings["normal"]: st.markdown(f'<div class="fc fc-g">✓ {f}</div>', unsafe_allow_html=True)
            if not found:
                st.markdown('<div style="text-align:center;color:#1e293b;padding:1.5rem;font-size:.84rem;">No specific flagged findings detected.</div>', unsafe_allow_html=True)

        with t4:
            st.markdown(f'<div style="font-size:.75rem;color:#334155;margin-bottom:.6rem;">Clinical prep sheet for your primary physician:</div>', unsafe_allow_html=True)
            prep_text = st.session_state.get("doctor_prep") or "No doctor prep sheet generated yet."
            st.markdown(f'<div style="line-height:1.78;color:#94a3b8;font-size:.86rem;max-height:300px;overflow-y:auto;padding-right:4px;">{prep_text.replace(chr(10),"<br>")}</div>', unsafe_allow_html=True)
            with st.expander("📋 Copy Prep Sheet"):
                st.code(prep_text, language=None)

        with t5:
            wc = st.session_state.word_count or 0
            cc = st.session_state.char_count or 0
            st.markdown(f'<div style="font-size:.7rem;color:#334155;margin-bottom:.5rem;">{wc:,} words · {cc:,} characters</div>', unsafe_allow_html=True)
            st.text_area("raw", value=st.session_state.report_text[:6000], height=260,
                          label_visibility="collapsed", key="raw_ta")

    st.markdown('</div>', unsafe_allow_html=True)

    # ── SECTION 4: Lab Results ──
    labs = st.session_state.lab_values
    if labs:
        st.markdown('<div style="height:.5rem"></div>', unsafe_allow_html=True)
        st.markdown('<div class="gc">', unsafe_allow_html=True)
        sec_header("🧪", "Lab Results", "Color-coded table with normal ranges, status, and trend indicators", "amber", 5)

        rows = ""
        for lab in labs:
            test = lab.get("test","Unknown")
            value = lab.get("value","—")
            num = lab.get("numeric")
            nrt = lab.get("normal_range_text") or "—"
            nl, nh = lab.get("normal_low"), lab.get("normal_high")
            icon, lbl, rcls, tcls = determine_lab_status(num, nl, nh)
            status = f'<span class="{tcls}">{icon} {lbl}</span>' if icon != "—" else '<span class="su">—</span>'

            tr = get_trend(test, num)
            if tr:
                arrow, pct, tcl, prev = tr
                trend_html = f'<span class="{tcl}" title="Prev: {prev}">{arrow} {pct}</span>'
            elif len(st.session_state.report_history) <= 1:
                trend_html = '<span class="tn2">★ First reading</span>'
            else:
                trend_html = '<span class="ts">—</span>'

            rows += f"""<tr class="{rcls}">
                <td><span class="tn">{test}</span></td>
                <td><span class="tv">{value}</span></td>
                <td><span class="tr">{nrt}</span></td>
                <td>{status}</td>
                <td>{trend_html}</td>
            </tr>"""

        st.markdown(f"""
        <table class="lt">
            <thead><tr><th>Test</th><th>Value</th><th>Normal Range</th><th>Status</th><th>Trend</th></tr></thead>
            <tbody>{rows}</tbody>
        </table>
        <div style="margin-top:.65rem;font-size:.7rem;color:#1e293b;display:flex;gap:1.1rem;">
            <span>🟢 Normal</span><span>🟡 Borderline</span><span>🔴 High / Low</span>
            <span style="color:#6366f1">★ First reading</span>
            <span style="color:#ef4444">↗ Trending up</span>
            <span style="color:#10b981">↘ Trending down</span>
        </div>""", unsafe_allow_html=True)
        # Historical trends visualization
        if len(st.session_state.report_history) > 1:
            st.markdown('<div style="margin-top:1.5rem; border-top: 1px solid rgba(255,255,255,0.06); padding-top:1rem;"></div>', unsafe_allow_html=True)
            st.markdown('<div style="font-size:.82rem;font-weight:700;color:#00d4ff;margin-bottom:.4rem;">📈 Interactive Trend Timeline</div>', unsafe_allow_html=True)
            
            # Get list of unique test names across all history
            all_tests = set()
            for hist in st.session_state.report_history:
                for lv in (hist.get("lab_values") or []):
                    if lv.get("test"):
                        all_tests.add(lv.get("test").strip())
            
            if all_tests:
                sel_trend_test = st.selectbox("Select test to track over time", sorted(list(all_tests)), key="trend_test_sel")
                
                # Build time series data
                trend_data = []
                for hist in st.session_state.report_history:
                    val = None
                    for lv in (hist.get("lab_values") or []):
                        if lv.get("test","").strip().lower() == sel_trend_test.lower():
                            val = lv.get("numeric")
                            break
                    if val is not None:
                        trend_data.append({
                            "Date": hist.get("timestamp", "—"),
                            "Value": float(val)
                        })
                
                if len(trend_data) > 0:
                    import pandas as pd
                    df = pd.DataFrame(trend_data)
                    df = df.set_index("Date")
                    st.line_chart(df, y="Value", color="#00d4ff")
                else:
                    st.info("Not enough numeric data points to plot this test.")

        st.markdown('</div>', unsafe_allow_html=True)

    # ── SECTION 6: Medical Term Explainer ──
    st.markdown('<div style="height:.5rem"></div>', unsafe_allow_html=True)
    st.markdown('<div class="gc">', unsafe_allow_html=True)
    sec_header("📖", "Medical Term Explainer", "Select any test to understand what it measures and what abnormal values indicate", "purple", 6)

    db_names = {k: MEDICAL_TERMS_DB[k]["name"] for k in MEDICAL_TERMS_DB}
    # Prioritise tests found in this report
    detected = [lv.get("test","").lower().strip() for lv in (labs or [])]
    matched = [k for k in MEDICAL_TERMS_DB if any(k in d or d in k for d in detected)]
    ordered = matched + [k for k in MEDICAL_TERMS_DB if k not in matched]
    options = {db_names[k]: k for k in ordered}

    sel_name = st.selectbox("Select test or term", list(options.keys()), key="term_sel", label_visibility="collapsed")
    term = MEDICAL_TERMS_DB[options[sel_name]]
    hi_li = "".join(f"<li>{h}</li>" for h in term["high_means"])
    lo_li = "".join(f"<li>{l}</li>" for l in term["low_means"])

    st.markdown(f"""
    <div class="term-card">
        <div class="term-name">{term['icon']} {term['name']}</div>
        <div class="term-desc">{term['description']}</div>
        <div class="term-norm">✅ Normal Range: {term['normal']}</div>
        <div class="term-grid">
            <div class="th-r"><div class="term-ht">🔴 High means:</div><ul class="term-ul">{hi_li}</ul></div>
            <div class="th-b"><div class="term-ht">🔵 Low means:</div><ul class="term-ul">{lo_li}</ul></div>
        </div>
    </div>""", unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

    # ── SECTION 7: Re-Analyze & Export ──
    st.markdown('<div style="height:.5rem"></div>', unsafe_allow_html=True)
    st.markdown('<div class="gc">', unsafe_allow_html=True)
    sec_header("📥", "Export & Re-Analyze", "Download your report or re-run the analysis with different settings", "green", 7)

    c_dl, c_ra = st.columns([1, 1])
    with c_dl:
        st.markdown('<div style="font-size:.78rem;color:#475569;font-weight:500;margin-bottom:.5rem;">⬇ Download Report</div>', unsafe_allow_html=True)
        fb, fn, mime = generate_download(st.session_state.explanation, st.session_state.explanation_language)
        st.download_button(
            label=f"⬇️  Download as {fn.rsplit('.',1)[-1].upper()}",
            data=fb, file_name=fn, mime=mime,
            use_container_width=True, key="dl_btn"
        )
        st.markdown(f'<div style="font-size:.7rem;color:#334155;margin-top:.35rem;">📄 {fn} · includes AI explanation + disclaimer</div>', unsafe_allow_html=True)

    with c_ra:
        st.markdown('<div style="font-size:.78rem;color:#475569;font-weight:500;margin-bottom:.5rem;">🔄 Re-Analyze</div>', unsafe_allow_html=True)
        r1, r2, r3 = st.columns([2, 2, 1])
        with r1:
            cur = st.session_state.explanation_language or "English"
            nl = st.selectbox("Lang", SUPPORTED_LANGUAGES, index=SUPPORTED_LANGUAGES.index(cur) if cur in SUPPORTED_LANGUAGES else 0, key="ra_lang")
        with r2:
            mo2 = {"llama-3.3-70b-versatile":"Llama 3.3 70B","llama-3.1-8b-instant":"Llama 3.1 8B (Fast)"}
            nml = st.selectbox("Model", list(mo2.values()), index=0 if st.session_state.selected_model == DEFAULT_MODEL else 1, key="ra_model")
            nm = [k for k,v in mo2.items() if v == nml][0]
        with r3:
            st.markdown('<div style="height:1.6rem"></div>', unsafe_allow_html=True)
            ra_btn = st.button("Run", use_container_width=True, key="ra_btn")
        if ra_btn:
            if not st.session_state.report_text:
                st.error("No report text. Upload first.")
            else:
                with st.spinner(f"Re-analyzing in {nl}…"):
                    t0 = time.time()
                    nexp, nlive = explain_report(api_key=api_key, report_text=st.session_state.report_text,
                                                  language=nl, model=nm, max_tokens=st.session_state.max_tokens)
                    nlabs = extract_lab_values(api_key, st.session_state.report_text, nm)
                    nprep = generate_doctor_prep(api_key, st.session_state.report_text, language=nl, model=nm)
                    st.session_state.update({
                        "explanation": nexp, "explanation_language": nl,
                        "used_live_api": nlive, "selected_model": nm,
                        "processing_time": round(time.time()-t0,1),
                        "lab_values": nlabs or st.session_state.lab_values,
                        "doctor_prep": nprep,
                        "qa_chat_history": [], "health_score": None,
                    })
                    st.session_state.report_history.append({
                        "filename": st.session_state.uploaded_filename or "report",
                        "timestamp": datetime.now().strftime("%H:%M"),
                        "language": nl, "report_text": st.session_state.report_text,
                        "explanation": nexp, "used_live_api": nlive,
                        "word_count": st.session_state.word_count, "char_count": st.session_state.char_count,
                        "processing_time": st.session_state.processing_time,
                        "lab_values": nlabs, "patient_details": st.session_state.patient_details,
                        "doctor_prep": nprep,
                    })
                st.rerun()
    st.markdown('</div>', unsafe_allow_html=True)

    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # ── ASK AI (Completely Separated) ──
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    st.markdown("""
    <div class="ai-divider">
        <div class="ai-divider-line"></div>
        <div class="ai-divider-label">💬 AI ASSISTANT</div>
        <div class="ai-divider-line"></div>
    </div>""", unsafe_allow_html=True)

    st.markdown('<div class="ai-zone">', unsafe_allow_html=True)
    sec_header("💬", "Ask AI About Your Report", "Get instant answers to any question — grounded entirely in your uploaded report", "purple")

    st.markdown('<div style="font-size:.8rem;color:#334155;margin-bottom:.9rem;">The AI will only answer based on your report content. It will not diagnose or prescribe treatment.</div>', unsafe_allow_html=True)

    # Chat history
    if st.session_state.qa_chat_history:
        chat = '<div class="chat-wrap">'
        for e in st.session_state.qa_chat_history:
            chat += (f'<div><div class="cb-u">{e["question"]}</div><div class="cm" style="text-align:right">{e["time"]}</div></div>'
                     f'<div><div class="cb-a">{e["answer"]}</div><div class="cm">MedAnalyze AI · {e["time"]}</div></div>')
        chat += '</div>'
        st.markdown(chat, unsafe_allow_html=True)

    # Input row
    ci1, ci2, ci3 = st.columns([5, 1, 1])
    with ci1:
        q = st.text_input("Q", placeholder="e.g. What does my elevated creatinine level mean?",
                           label_visibility="collapsed", key="qa_q")
    with ci2:
        ask = st.button("Ask →", use_container_width=True, key="qa_ask")
    with ci3:
        if st.session_state.qa_chat_history:
            if st.button("🗑 Clear", use_container_width=True, key="qa_clr"):
                st.session_state.qa_chat_history = []
                st.rerun()

    if ask and q and q.strip():
        with st.spinner("🤔 Generating answer…"):
            ans, _ = answer_question(
                api_key=api_key,
                report_text=st.session_state.report_text or "",
                explanation=st.session_state.explanation or "",
                question=q.strip(),
                model=st.session_state.selected_model,
            )
        st.session_state.qa_chat_history.append({
            "question": q.strip(), "answer": ans,
            "time": datetime.now().strftime("%H:%M"),
        })
        st.rerun()

    st.markdown('</div>', unsafe_allow_html=True)

    # ── Disclaimer ──
    st.markdown("""
    <div style="text-align:center;padding:1.1rem 0 .3rem;font-size:.68rem;color:#0f1a2e;
                border-top:1px solid rgba(255,255,255,0.04);margin-top:1.1rem;">
        ⚠️ MedAnalyze AI is for informational purposes only and does not replace professional medical advice.<br>
        Always consult a qualified healthcare provider for interpretation of medical results.
    </div>""", unsafe_allow_html=True)


# ─────────────────────────────────────────────────────────────────────────────
# Router
# ─────────────────────────────────────────────────────────────────────────────
def main():
    inject_css()
    init_session_state()
    if st.session_state.authenticated:
        render_dashboard()
    else:
        render_login_page()


if __name__ == "__main__":
    main()
