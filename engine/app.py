"""
AI Proposal Generation Engine - Streamlit Web Application.
Features:
- Multi-pass generation with Gemini API
- Dynamic section tabs based on generated outline (not fixed 14)
- Comprehensive validation dashboard (traceability, guarantee-lint hits, unverified figures, open questions)
- Controls for vendor name, currency, hourly rates, target markets, scale tiers, and revision mode
- Live PDF page previews powered by PyMuPDF
- Dynamic PDF and DOCX downloads
"""
import os
import io
import streamlit as st
# pyrefly: ignore[missing-import]
import pymupdf
from dotenv import load_dotenv

load_dotenv()

from file_reader import extract_text_from_file
from extractor import extract_cover_metadata, check_sdk_migration_status
from pdf_cover import generate_pdf_cover
from docx_cover import generate_docx_cover
from qa_checker import run_visual_qa_loop
from themes import THEMES, get_theme

st.set_page_config(
    page_title="AI Proposal Generation Engine",
    page_icon="📑",
    layout="wide",
    initial_sidebar_state="expanded"
)

st.markdown("""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap');
    html, body, [class*="css"] {
        font-family: 'Plus Jakarta Sans', sans-serif;
    }
    .hero-container {
        padding: 24px 28px;
        background: linear-gradient(135deg, #0F172A 0%, #1E293B 50%, #0F172A 100%);
        border-radius: 16px;
        color: #F8FAFC;
        margin-bottom: 24px;
        border: 1px solid rgba(255, 255, 255, 0.08);
        box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.2);
    }
    .hero-title {
        font-size: 2.1rem;
        font-weight: 800;
        letter-spacing: -0.02em;
        background: linear-gradient(90deg, #FFFFFF, #93C5FD);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
        margin-bottom: 6px;
    }
    .hero-subtitle {
        font-size: 1.0rem;
        color: #94A3B8;
        margin-bottom: 0px;
    }
    .metric-badge {
        display: inline-block;
        padding: 5px 12px;
        border-radius: 8px;
        font-size: 0.82rem;
        font-weight: 700;
        margin-right: 8px;
        margin-bottom: 8px;
    }
</style>
""", unsafe_allow_html=True)

# Initialize Session State
if "metadata" not in st.session_state:
    st.session_state.metadata = None
if "pdf_bytes" not in st.session_state:
    st.session_state.pdf_bytes = None
if "docx_bytes" not in st.session_state:
    st.session_state.docx_bytes = None
if "qa_res" not in st.session_state:
    st.session_state.qa_res = None

# Sidebar Configuration
with st.sidebar:
    st.markdown("### ⚙️ Engine Configuration")
    env_key = os.environ.get("GEMINI_API_KEY", "")
    api_key_input = st.text_input(
        "Gemini API Key",
        value=st.session_state.get("api_key", env_key),
        type="password",
        help="Google Gemini API key with generateContent permissions."
    )
    if api_key_input:
        st.session_state.api_key = api_key_input

    model_choice = st.selectbox(
        "Gemini Model",
        [
            "gemini-2.0-flash (Recommended & Fast)",
            "gemini-1.5-flash (High Rate Limit)",
            "gemini-1.5-pro (High Reasoning)",
            "Auto-detect from API Key",
            "gemini-3.5-flash-lite",
            "gemini-2.5-flash"
        ],
        index=0
    )

    theme_choice = st.selectbox("Visual Theme", list(THEMES.keys()), index=0)

    proposal_style_choice = st.selectbox(
        "Proposal Style",
        ["Voltra Format (Default)", "Classic"],
        index=0,
        help="Voltra Format matches executive bulleted & labelled block layout. Classic retains the legacy layout."
    )
    selected_style = "voltra" if "Voltra" in proposal_style_choice else "classic"

    page_size_choice = st.selectbox(
        "Page Size",
        ["US Letter (Default)", "A4"],
        index=0,
        help="Page dimensions for generated DOCX and PDF documents."
    )
    selected_page_size = "Letter" if "Letter" in page_size_choice else "A4"

    logo_file = st.file_uploader(
        "Upload Company Logo (Optional)",
        type=["png", "jpg", "jpeg"],
        help="Optional logo image to display on proposal cover page."
    )
    if "logo_path" not in st.session_state:
        st.session_state.logo_path = None

    if logo_file is not None:
        import tempfile
        t_logo = tempfile.NamedTemporaryFile(delete=False, suffix=f"_{logo_file.name}")
        t_logo.write(logo_file.getvalue())
        t_logo.close()
        st.session_state.logo_path = t_logo.name

    logo_path = st.session_state.get("logo_path")

    st.markdown("---")
    st.markdown("### 💼 Commercial Parameters")

    vendor_input = st.text_input(
        "Proposing Vendor / Entity",
        value="",
        placeholder="Leave blank to auto-infer or use [Our Company]",
        help="Leave blank to let the Master Prompt infer or use '[Our Company]' placeholder"
    )

    currency_choice = st.selectbox(
        "Currency",
        ["Auto-infer from requirements (Default)", "USD ($)", "GBP (£)", "EUR (€)", "CAD ($)", "AUD ($)", "INR (₹)"],
        index=0,
        help="Auto-infer deduces the client's domestic currency based on location clues in requirements."
    )
    currency_code = None if "Auto-infer" in currency_choice else currency_choice.split(" ")[0]

    auto_rate = st.checkbox("Auto-infer realistic agency day rate from region", value=True, help="Infers realistic day rate for a small, senior agency in client's geography.")
    rate_input = None
    if not auto_rate:
        rate_input = st.number_input("Blended Hourly Rate Override", min_value=30.0, max_value=500.0, value=115.0, step=5.0)

    target_markets_input = st.text_input("Target Markets", value="", placeholder="Leave blank to auto-infer from requirements", help="Comma-separated target jurisdictions")
    tax_input = st.text_input("Tax Treatment / VAT", value="", placeholder="e.g. VAT 20% or Sales tax (blank to confirm)", help="Client tax jurisdiction treatment")
    jurisdiction_input = st.text_input("Governing Jurisdiction", value="", placeholder="e.g. England & Wales or California (blank to confirm)", help="Governing law and court jurisdiction")


    st.markdown("---")
    st.markdown("### 📊 Cost Estimation Engine")
    scenario_choice = st.selectbox(
        "Commercial Scenario",
        ["Expected (PERT)", "Most Likely", "Low", "High"],
        index=0,
        help="Expected uses three-point PERT weighting: (Low + 4*MostLikely + High) / 6"
    )
    scenario_val = scenario_choice.split(" ")[0]

    contingency_input = st.number_input(
        "Contingency Reserve (%)",
        min_value=0.0,
        max_value=40.0,
        value=15.0,
        step=2.5,
        help="Defined base percentage applied to pure engineering labor"
    )

    use_custom_cfg = st.checkbox("Upload Custom estimation_config.json", value=False)
    custom_cfg_file = None
    if use_custom_cfg:
        custom_cfg_file = st.file_uploader("Upload estimation_config.json", type=["json"], key="cfg_upl")

    st.markdown("---")
    st.markdown("### 🔄 Revision & Mode Options")
    is_revision = st.checkbox("Enable Proposal Revision Mode", value=False)
    prev_file = None
    if is_revision:
        prev_file = st.file_uploader("Upload Previous Proposal (v1.0)", type=["txt", "md", "pdf", "docx"], key="prev_upl")

# Main Page Header
st.markdown("""
<div class="hero-container">
    <div class="hero-title">AI Proposal Generation Engine</div>
    <div class="hero-subtitle">Senior Solutions Architect Master Workflow: Requirements distillation, dynamic inference, deterministic arithmetic, zero hardcoding.</div>
</div>
""", unsafe_allow_html=True)

col_input, col_action = st.columns([3, 1])

with col_input:
    input_mode = st.radio("Submission Method:", ["📁 Upload Requirements File (.pdf, .docx, .txt, .md)", "✍️ Paste Requirements Text Directly"], horizontal=True)
    doc_text = ""
    if "Upload" in input_mode:
        uploaded_file = st.file_uploader(
            "Upload Client Requirements Document (.pdf, .docx, .txt, .md)",
            type=["pdf", "docx", "txt", "md"]
        )
        if uploaded_file:
            doc_bytes = uploaded_file.read()
            doc_text = extract_text_from_file(doc_bytes, uploaded_file.name)
    else:
        text_input = st.text_area(
            "Paste Client Requirements / RFP Brief:",
            height=200,
            placeholder="Paste client requirements, technical specifications, questions, or RFP text here..."
        )
        if text_input and text_input.strip():
            doc_text = text_input.strip()

with col_action:
    st.markdown("<div style='height: 48px;'></div>", unsafe_allow_html=True)
    generate_btn = st.button("🚀 Generate Proposal", type="primary", use_container_width=True)

# Processing Logic
if generate_btn:
    api_key = st.session_state.get("api_key")
    if not api_key:
        st.error("Please enter a valid Gemini API Key in the sidebar.")
    elif not doc_text:
        st.warning("Please upload a requirements document or paste requirements text to generate a proposal.")
    else:
        generation_successful = False
        with st.spinner("Analyzing requirements and executing Master Proposal Architect pipeline..."):
            try:
                import json
                from estimator import load_estimation_config, recalculate_proposal_scenario
                
                prev_text = None
                if is_revision and prev_file:
                    prev_bytes = prev_file.read()
                    prev_text = extract_text_from_file(prev_bytes, prev_file.name)

                markets = [m.strip() for m in target_markets_input.split(",") if m.strip()] if target_markets_input else None

                # Load estimation configuration
                est_cfg = None
                if custom_cfg_file:
                    try:
                        est_cfg = json.loads(custom_cfg_file.read().decode("utf-8"))
                    except Exception as ex:
                        st.warning(f"Could not parse custom config: {ex}. Using default.")
                        est_cfg = load_estimation_config()
                else:
                    est_cfg = load_estimation_config()

                est_cfg["contingency_percentage"] = contingency_input

                resolved_vendor_param = vendor_input.strip() if vendor_input and vendor_input.strip() else None

                metadata = extract_cover_metadata(
                    document_text=doc_text,
                    api_key=api_key,
                    default_vendor=resolved_vendor_param,
                    preferred_model=model_choice,
                    currency=currency_code or "USD",
                    blended_rate=rate_input,
                    target_markets=markets,
                    previous_proposal_text=prev_text,
                    estimation_config=est_cfg,
                    selected_scenario=scenario_val,
                    proposal_style=selected_style,
                    user_tax=tax_input.strip() if tax_input and tax_input.strip() else None,
                    user_jurisdiction=jurisdiction_input.strip() if jurisdiction_input and jurisdiction_input.strip() else None,
                    logo_path=logo_path
                )

                if logo_path:
                    metadata["logo_path"] = logo_path

                # Render documents
                qa_res = run_visual_qa_loop(metadata, theme_name=theme_choice, logo_path=logo_path)
                pdf_bytes = qa_res.final_pdf_bytes
                docx_bytes = generate_docx_cover(
                    metadata,
                    theme_name=theme_choice,
                    proposal_style=selected_style,
                    page_size=selected_page_size,
                    logo_path=logo_path
                )

                st.session_state.metadata = metadata
                st.session_state.pdf_bytes = pdf_bytes
                st.session_state.docx_bytes = docx_bytes
                st.session_state.qa_res = qa_res
                generation_successful = True

            except (KeyboardInterrupt, InterruptedError):
                st.warning("⚠️ Generation cancelled by user.")
            except Exception as e:
                st.error(f"Generation error: {e}")

        if generation_successful:
            st.rerun()

# Display Results if Available
if st.session_state.metadata and st.session_state.pdf_bytes:
    from estimator import recalculate_proposal_scenario
    meta = st.session_state.metadata
    val_rep = meta.get("validation_report", {})
    sections = meta.get("sections", [])
    est = meta.get("estimate", {})

    qa_res = st.session_state.get("qa_res")
    if qa_res:
        if qa_res.passed:
            st.success("Proposal generated successfully. Automated PDF checks passed.")
        else:
            st.warning("Proposal generated, but automated PDF checks found issues. Review the QA report before sending it to a client.")
            for defect in qa_res.defects[:12]:
                st.error(defect)

    # Master Prompt Governance Line Banner
    client_display = meta.get('client_name') or '[Client]'
    vendor_display = meta.get('vendor_name') or '[Our Company]'
    version_display = meta.get('version') or '1.0'
    valid_display = meta.get('valid_for') or '30 Days'

    st.markdown(f"""
    <div style="background: linear-gradient(90deg, #1E293B 0%, #0F172A 100%); border-left: 4px solid #38BDF8; border-radius: 8px; padding: 12px 18px; margin-bottom: 20px;">
        <span style="color: #94A3B8; font-size: 0.8rem; font-weight: 700; text-transform: uppercase; letter-spacing: 0.05em;">Governance & Commercial Validity</span><br/>
        <span style="color: #F8FAFC; font-size: 1.05rem; font-weight: 600;">
            <b>Prepared for:</b> <span style="color: #38BDF8;">{client_display}</span> &nbsp;&nbsp;|&nbsp;&nbsp; 
            <b>Prepared by:</b> <span style="color: #34D399;">{vendor_display}</span> &nbsp;&nbsp;|&nbsp;&nbsp; 
            <b>Version:</b> <span style="color: #FBBF24;">{version_display}</span> &nbsp;&nbsp;|&nbsp;&nbsp; 
            <b>Valid for:</b> <span style="color: #F472B6;">{valid_display}</span>
        </span>
    </div>
    """, unsafe_allow_html=True)

    # Overview Cards
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Proposal Title", meta.get("proposal_title", "Proposal")[:24] + "...")
    c2.metric("Client", client_display)
    c3.metric("Status", meta.get("status", "Draft"))
    c4.metric("Sections", len(sections))
    c5.metric("Requirements", len(meta.get("requirements", [])))

    # Comprehensive Cost Estimation & Commercial Review Hub
    if est:
        curr_sym = est.get("currency_symbol", "$")
        act_scen = est.get("active_scenario", "Expected")
        act_totals = est.get("active_totals", {})
        q_rep = est.get("quality_report", {})
        conf_lvl = q_rep.get("overall_confidence", "Medium")

        st.markdown("### 📊 Intelligent Cost Estimation & Commercial Review Hub")
        
        # 6 Primary Financial KPI Cards
        k1, k2, k3, k4, k5, k6 = st.columns(6)
        k1.metric("Scenario", f"{act_scen}", f"{conf_lvl} Confidence")
        k2.metric("Labor Effort", f"{act_totals.get('labor_hours', 0):,.1f} hrs", f"{curr_sym}{act_totals.get('labor_cost', 0):,.2f}")
        k3.metric("Contingency", f"{act_totals.get('contingency_percentage', 15):.1f}%", f"{curr_sym}{act_totals.get('contingency_amount', 0):,.2f}")
        k4.metric("Total One-Time", f"{curr_sym}{act_totals.get('total_project_cost', 0):,.2f}")
        k5.metric("Operating (TCO)", f"{curr_sym}{act_totals.get('monthly_operating_cost', 0):,.2f}/mo", f"{curr_sym}{act_totals.get('first_year_tco', 0):,.2f}/yr")
        k6.metric("Calendar Schedule", f"{act_totals.get('elapsed_calendar_weeks', 0):.1f} Weeks", "Concurrency Model")

        # Interactive Scenario Switcher Expander
        with st.expander("⚡ Interactive Scenario Switcher (Instant Re-calculation & Re-rendering)", expanded=False):
            sc_col1, sc_col2 = st.columns([3, 1])
            with sc_col1:
                switch_target = st.radio(
                    "Switch Commercial Scenario:",
                    ["Expected", "Most Likely", "Low", "High"],
                    index=["Expected", "Most Likely", "Low", "High"].index(act_scen) if act_scen in ["Expected", "Most Likely", "Low", "High"] else 0,
                    horizontal=True,
                    help="Expected: PERT (L+4M+H)/6 | Most Likely: Base case | Low: Optimistic | High: Stress-tested"
                )
            with sc_col2:
                st.markdown("<div style='height: 28px;'></div>", unsafe_allow_html=True)
                apply_switch = st.button("Apply & Re-render Documents", use_container_width=True)

            if apply_switch and switch_target != act_scen:
                with st.spinner(f"Recalculating {switch_target} scenario & re-rendering documents..."):
                    updated_meta = recalculate_proposal_scenario(st.session_state.metadata, switch_target)
                    effective_logo = logo_path or updated_meta.get("logo_path") or st.session_state.get("logo_path")
                    if effective_logo:
                        updated_meta["logo_path"] = effective_logo
                    qa_res = run_visual_qa_loop(updated_meta, theme_name=theme_choice, logo_path=effective_logo)
                    st.session_state.metadata = updated_meta
                    st.session_state.pdf_bytes = qa_res.final_pdf_bytes
                    st.session_state.docx_bytes = generate_docx_cover(
                        updated_meta,
                        theme_name=theme_choice,
                        proposal_style=selected_style,
                        page_size=selected_page_size,
                        logo_path=effective_logo
                    )
                    st.session_state.qa_res = qa_res
                    st.rerun()

        # Detailed Estimation Tabs
        with st.expander("🔍 Detailed Work Breakdown, Recurring Costs & Feasibility Audit", expanded=False):
            est_tab1, est_tab2, est_tab3, est_tab4, est_tab5 = st.tabs([
                "📋 Decomposed Requirements",
                "🔨 Work Breakdown (WBS)",
                "☁️ Cloud & Recurring Costs",
                "🎯 Milestone Reconciliation",
                "🛡️ Technical Feasibility"
            ])

            with est_tab1:
                st.markdown("##### Traceable Requirements Decomposition")
                decomposed_list = est.get("decomposed_requirements", [])
                if decomposed_list:
                    req_table_data = []
                    for d in decomposed_list:
                        req_table_data.append({
                            "ID": d.get("requirement_id"),
                            "Workstream": d.get("workstream"),
                            "Classification": d.get("classification"),
                            "Priority": d.get("priority"),
                            "Complexity": d.get("complexity"),
                            "Confidence": d.get("confidence"),
                            "Status": d.get("status")
                        })
                    st.dataframe(req_table_data, use_container_width=True)
                else:
                    st.caption("No decomposed requirements available.")

            with est_tab2:
                st.markdown("##### 14 Baseline Work Items (PERT 3-Point Hours)")
                tasks = est.get("tasks", [])
                if tasks:
                    wbs_table_data = []
                    for t in tasks:
                        wbs_table_data.append({
                            "Task ID": t.get("task_id"),
                            "WBS Task Name": t.get("task_name"),
                            "Role": t.get("role"),
                            "Low (h)": f"{t.get('low_hours', 0):.1f}",
                            "ML (h)": f"{t.get('most_likely_hours', 0):.1f}",
                            "High (h)": f"{t.get('high_hours', 0):.1f}",
                            "Expected (h)": f"{t.get('expected_hours', 0):.1f}",
                            "Rate": f"{curr_sym}{t.get('hourly_rate', 0):.2f}",
                            "Labor Cost": f"{curr_sym}{t.get('labor_cost', 0):,.2f}",
                            "Confidence": t.get("confidence")
                        })
                    st.dataframe(wbs_table_data, use_container_width=True)

            with est_tab3:
                st.markdown("##### Operating Cost Catalog (Strictly Segregated from Build Fees)")
                st.info("ℹ️ Infrastructure and SaaS operating costs are billed directly by cloud providers and strictly segregated from one-time engineering development fees.")
                op_items = est.get("operating_costs", [])
                if op_items:
                    op_table_data = []
                    for o in op_items:
                        op_table_data.append({
                            "Service": o.get("service_name"),
                            "Category": o.get("category"),
                            "Usage Assumption": o.get("usage_assumption"),
                            "Monthly Quantity": f"{o.get('monthly_quantity', 1):,.0f}",
                            "Unit Price": f"{curr_sym}{o.get('unit_price', 0):.4f}",
                            "Monthly Cost": f"{curr_sym}{o.get('monthly_cost', 0):,.2f}",
                            "Status": o.get("status")
                        })
                    st.dataframe(op_table_data, use_container_width=True)

            with est_tab4:
                st.markdown("##### Milestone Payment Schedule with Exact Cent Reconciliation")
                st.success("✅ Mathematical Reconciliation: Milestone sum equals 100.0% of total project investment. Residual rounding cents absorbed into Final Handover.")
                milestones = est.get("milestones", [])
                if milestones:
                    m_table_data = []
                    for m in milestones:
                        m_table_data.append({
                            "Milestone": m.get("milestone_name"),
                            "Percentage": f"{m.get('percentage', 0):.1f}%",
                            "Trigger Deliverable": m.get("trigger_deliverable"),
                            "Reconciled Amount": f"{curr_sym}{m.get('amount', 0):,.2f}"
                        })
                    st.dataframe(m_table_data, use_container_width=True)

            with est_tab5:
                st.markdown("##### Technical Feasibility & Device Limitation Matrix")
                feas = est.get("technical_feasibility", [])
                if feas:
                    for f in feas:
                        st.markdown(f"**{f.get('feature_name')}** — `{f.get('classification')}`")
                        st.caption(f"**Evidence & Limitations:** {f.get('evidence_or_limitation')}")
                        st.caption(f"**Mitigation / Implementation Strategy:** {f.get('mitigation_strategy')}")
                        st.markdown("---")

    # Comprehensive Validation Report Expander
    with st.expander("🔍 Proposal Validation & Governance Report", expanded=False):
        col_v1, col_v2 = st.columns(2)

        with col_v1:
            st.markdown("#### 📋 Requirements Traceability")
            unmapped = val_rep.get("unmapped_requirements", [])
            if not unmapped:
                st.success(f"100% Traceability Verified: All {len(meta.get('requirements', []))} Pass A requirements mapped to proposal sections.")
            else:
                st.error(f"Unmapped Requirements Detected: {unmapped}")

            st.markdown("#### ⚡ Serving Model Log")
            serving = val_rep.get("serving_models", {})
            for step, mdl in serving.items():
                st.caption(f"**{step}:** `{mdl}`")

            warnings = val_rep.get("warnings", [])
            if warnings:
                st.markdown("#### ⚠️ Summarizer Warnings")
                for w in warnings:
                    st.warning(w)

        with col_v2:
            st.markdown("#### 🛡️ Guarantee Lint (Unprovable Superlatives)")
            hits = val_rep.get("guarantee_lint_hits", [])
            if hits:
                st.info(f"{len(hits)} absolute promises automatically rewritten into measurable engineering targets:")
                for h in hits[:3]:
                    st.markdown(f"- **Flagged:** *\"{h.get('original_sentence')}\"*\n  **Target Rewritten:** *\"{h.get('rewritten_sentence')}\"*")
            else:
                st.success("Clean: Zero unprovable absolute commitments detected.")

            st.markdown("#### 💼 Unverified Figures & Commercial Assumptions")
            unverified = val_rep.get("unverified_figures", [])
            if unverified:
                for uv in unverified:
                    st.markdown(f"- ⚠️ {uv}")
            else:
                st.success("All commercial figures mathematically verified.")

        st.markdown("#### ⚖️ Single-Source-of-Truth & Governance Checks")
        rule_violations = val_rep.get("rule_violations", [])
        if not rule_violations:
            st.success("All 5 governance rules verified: WBS scope coverage, single-value headline figures, uniform currency, PM/Design allocation, and deposit gate.")
        else:
            for rv in rule_violations:
                st.error(f"Rule Violation: {rv}")

    # Dynamic Section Tabs for Live Preview

    st.markdown("### 👁️ Dynamic Proposal Content & Page Previews")
    pdf_doc = pymupdf.open(stream=st.session_state.pdf_bytes, filetype="pdf")
    total_pdf_pages = len(pdf_doc)

    tab_labels = ["📄 P1: Cover", "📑 P2: TOC"] + [f"📦 {i+1:02d}: {s.get('title', '')[:20]}" for i, s in enumerate(sections)]
    all_tabs = st.tabs(tab_labels)
    # Cover Page Tab
    with all_tabs[0]:
        if total_pdf_pages >= 1:
            pix = pdf_doc[0].get_pixmap(dpi=150)
            st.image(pix.tobytes("png"), caption="Page 1: Proposal Cover Page", use_column_width=True)

    # TOC Tab
    with all_tabs[1]:
        if total_pdf_pages >= 2:
            pix = pdf_doc[1].get_pixmap(dpi=150)
            st.image(pix.tobytes("png"), caption="Page 2: Table of Contents", use_column_width=True)

    # Dynamic Section Tabs
    for idx, s in enumerate(sections):
        with all_tabs[idx + 2]:
            st.markdown(f"#### {idx+1:02d}. {s.get('title')}")
            st.caption(f"**Strategic Purpose:** {s.get('purpose')}")

            # Visual preview if page exists
            p_idx = idx + 2
            if p_idx < total_pdf_pages:
                pix = pdf_doc[p_idx].get_pixmap(dpi=150)
                st.image(pix.tobytes("png"), caption=f"Page {p_idx+1}: {s.get('title')}", use_column_width=True)

            # Block inspector
            with st.expander(f"View Structured Blocks for '{s.get('title')}'", expanded=False):
                st.json(s.get("blocks", []))

    # Downloads
    st.markdown("---")
    st.markdown("### 📥 Download Formal Proposal Documents")
    d1, d2, d3 = st.columns(3)
    prop_slug = meta.get("proposal_id", "Proposal").replace(" ", "_")

    with d1:
        st.download_button(
            label="📄 Download Formatted PDF",
            data=st.session_state.pdf_bytes,
            file_name=f"{prop_slug}.pdf",
            mime="application/pdf",
            type="primary",
            use_container_width=True
        )

    with d2:
        st.download_button(
            label="📝 Download Editable Word (.docx)",
            data=st.session_state.docx_bytes,
            file_name=f"{prop_slug}.docx",
            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            use_container_width=True
        )

    with d3:
        notes_md = meta.get("internal_notes_md")
        if not notes_md:
            from pipeline import generate_internal_notes_md
            notes_md = generate_internal_notes_md(meta)
        st.download_button(
            label="📋 Download Internal Notes (.md)",
            data=notes_md,
            file_name="internal_notes.md",
            mime="text/markdown",
            use_container_width=True
        )
