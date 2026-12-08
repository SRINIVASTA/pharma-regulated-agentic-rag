import sys
import json
import tempfile
from collections import Counter
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[1]))

import streamlit as st
import pandas as pd

from src.pipelines.live_fetcher import (
    COMPANY_DRUG_MAP,
    fetch_live_fda_catalog,
    seed_sponsor_fallback,
    fetch_live_clinical_trials,
    fetch_live_fda_events,
    load_lakehouse_tables,
    TRIALS_CSV,
    FDA_CSV,
)
from src.agents.copilot_agent import run_copilot_workflow
from src.governance.guardrails import (
    verify_audit_chain,
    sanitize_dataframe_phi,
    record_electronic_signoff,
    write_audit_log,
)
from src.governance.pharma_pdf_builder import build_pharma_brief_pdf
from src.governance.email_service import EnterpriseEmailService
from src.ui_theme import inject_app_css, render_brand_footer


st.set_page_config(page_title="Pharma Regulated Agentic RAG", page_icon="🧬", layout="wide")
inject_app_css()

st.title("🧬 Pharma Regulated Agentic AI & RAG Copilot")
st.caption("Governed Clinical Trials & Pharmacovigilance Intelligence | Live NIH ClinicalTrials.gov v2 + openFDA CSV Lakehouse")

if "drug_catalog" not in st.session_state:
    st.session_state["drug_catalog"] = {k: list(v) for k, v in COMPANY_DRUG_MAP.items()}
if "latest_result" not in st.session_state:
    st.session_state["latest_result"] = None
if "signed_off_hash" not in st.session_state:
    st.session_state["signed_off_hash"] = None
if "last_query" not in st.session_state:
    st.session_state["last_query"] = ""

with st.sidebar:
    st.header("1. Live Regulatory Data Sync")

    if st.button("🌐 Discover Live FDA Sponsors & Drugs", use_container_width=True):
        with st.spinner("Querying openFDA & ClinicalTrials.gov catalog..."):
            try:
                live_map = fetch_live_fda_catalog(limit=30)
                st.session_state["drug_catalog"] = live_map
                st.success(f"Discovered {len(live_map)} active FDA sponsors!")
            except Exception as e:
                st.warning(f"Using governed baseline catalog ({e})")

    active_catalog = st.session_state["drug_catalog"]
    sponsor_list = sorted(active_catalog.keys(), key=str.lower) + ["Custom..."]
    sponsor_choice = st.selectbox("Clinical Trial Sponsor", sponsor_list)
    sponsor_input = st.text_input("Enter Custom Sponsor", value="") if sponsor_choice == "Custom..." else sponsor_choice

    mapped_drugs = sorted(active_catalog.get(sponsor_choice, []), key=str.lower) + ["Custom..."]
    drug_choice = st.selectbox("FDA Drug Product (FAERS)", mapped_drugs)
    drug_input = st.text_input("Enter Custom FDA Drug", value="") if drug_choice == "Custom..." else drug_choice

    current_pair = (sponsor_input.strip(), drug_input.strip())
    if current_pair[0] and current_pair[1] and st.session_state.get("active_pair") != current_pair:
        seed_sponsor_fallback(current_pair[0], current_pair[1])
        st.session_state["active_pair"] = current_pair

    if st.button("🔄 Sync Selected Sponsor & Drug", use_container_width=True):
        with st.spinner(f"Fetching live {sponsor_input} trials & {drug_input} safety reports..."):
            seed_sponsor_fallback(sponsor_input, drug_input)
            st.session_state["active_pair"] = current_pair
            trials_msg, fda_msg = "", ""
            try:
                t_df = fetch_live_clinical_trials(sponsor=sponsor_input, limit=15, replace=True)
                trials_msg = f"ClinicalTrials.gov ({sponsor_input}): {len(t_df)} live trials loaded"
            except Exception:
                trials_msg = f"ClinicalTrials.gov ({sponsor_input}): loaded governed baseline trials"

            try:
                f_df = fetch_live_fda_events(drug_name=drug_input, limit=15, replace=True)
                fda_msg = f"openFDA FAERS ({drug_input}): {len(f_df)} live safety reports loaded"
            except Exception as e:
                fda_msg = f"openFDA FAERS ({drug_input}): {e}"

            st.success(f"{trials_msg}\n\n{fda_msg}")

    st.divider()
    st.header("2. Upload Custom CSV (Optional)")
    uploaded_trials = st.file_uploader("Upload Clinical Trials CSV", type=["csv"])
    if uploaded_trials is not None:
        up_t_df = pd.read_csv(uploaded_trials, dtype=str).fillna("")
        up_t_df, t_phi_flags = sanitize_dataframe_phi(up_t_df)
        if "classification" not in up_t_df.columns:
            up_t_df["classification"] = "PUBLIC_REGULATORY"
        up_t_df.to_csv(TRIALS_CSV, index=False)
        phi_note = f" (Scrubbed PHI: {', '.join(t_phi_flags)})" if t_phi_flags else ""
        st.success(f"Loaded {len(up_t_df)} custom trial rows!{phi_note}")

    uploaded_fda = st.file_uploader("Upload Safety Events CSV", type=["csv"])
    if uploaded_fda is not None:
        up_f_df = pd.read_csv(uploaded_fda, dtype=str).fillna("")
        up_f_df, f_phi_flags = sanitize_dataframe_phi(up_f_df)
        if "classification" not in up_f_df.columns:
            up_f_df["classification"] = "RESTRICTED_PV_DATA"
        up_f_df.to_csv(FDA_CSV, index=False)
        phi_note = f" (Scrubbed PHI: {', '.join(f_phi_flags)})" if f_phi_flags else ""
        st.success(f"Loaded {len(up_f_df)} custom safety rows!{phi_note}")
    st.divider()
    st.header("3. Access Governance (RBAC)")
    user_role = st.selectbox(
        "Active User Role",
        ["Clinical_Scientist", "Safety_Officer", "External_Auditor"],
        help="External_Auditor is blocked from viewing Restricted Pharmacovigilance (FAERS) records."
    )

    st.divider()
    st.header("4. Synthesis Engine Mode")
    engine_mode = st.radio(
        "Select Execution Mode:",
        ["Local Grounded Mode (No API Key)", "Groq Cloud LLM (API Key)"],
        index=0,
        help="Switch between zero-API local extractive grounding and Groq cloud LLM synthesis."
    )

    try:
        default_groq = st.secrets.get("GROQ_API_KEY", "")
    except Exception:
        default_groq = ""

    api_key = ""
    model_choice = "openai/gpt-oss-120b"
    if engine_mode == "Groq Cloud LLM (API Key)":
        api_key = st.text_input(
            "Groq API Key",
            value=default_groq,
            type="password",
            placeholder="gsk_..."
        )
        model_choice = st.selectbox(
            "Groq Model",
            [
                "openai/gpt-oss-120b",
                "openai/gpt-oss-20b",
                "qwen/qwen3.8-27b",
            ]
        )
        if not api_key.strip():
            st.warning("Enter a Groq API key above (or add GROQ_API_KEY in Secrets). Falling back to Local Mode until provided.")

    st.divider()
    st.header("5. Export & Email Brief")
    latest_res = st.session_state.get("latest_result")
    if latest_res:
        sanitized_q_text = latest_res.get("audit_record", {}).get(
            "sanitized_query", st.session_state.get("last_query", "")
        )
        sidebar_pdf_bytes = build_pharma_brief_pdf(
            sponsor=sponsor_input,
            drug_name=drug_input,
            user_role=user_role,
            sanitized_query=sanitized_q_text,
            result=latest_res,
            signed_off_hash=st.session_state.get("signed_off_hash"),
        )
        sidebar_pdf_name = f"Regulated_Brief_{sponsor_input.replace(' ', '_')}_{drug_input}.pdf"

        st.download_button(
            "📄 Download Letterhead PDF",
            data=sidebar_pdf_bytes,
            file_name=sidebar_pdf_name,
            mime="application/pdf",
            use_container_width=True,
        )

        recipient_emails = st.text_input(
            "Recipient Email(s)",
            placeholder="reviewer@pharma.com",
            key="sidebar_email_recipients",
        )
        custom_subject = st.text_input(
            "Email Subject",
            value=f"Regulated Clinical & PV Brief: {sponsor_input} ({drug_input})",
            key="sidebar_email_subject",
        )
        dispatch_pin_input = st.text_input(
            "Admin Dispatch PIN",
            type="password",
            placeholder="Enter PIN to send email",
            key="sidebar_dispatch_pin",
        )
        if st.button("✉️ Send PDF via Gmail", use_container_width=True, key="sidebar_send_email_btn"):
            try:
                gmail_cfg = st.secrets["gmail"]
                sender_email = gmail_cfg["username"]
                app_password = gmail_cfg["app_password"]
                expected_pin = str(gmail_cfg.get("dispatch_pin", "")).strip()
            except Exception as sec_err:
                st.error(f"Missing `[gmail]` (`username`, `app_password`) in Secrets ({sec_err}).")
                sender_email, app_password, expected_pin = "", "", ""

            if expected_pin and dispatch_pin_input.strip() != expected_pin:
                st.error("Invalid Dispatch PIN. Public visitors can download the PDF directly above.")
            elif sender_email and app_password:
                if not recipient_emails.strip():
                    st.warning("Enter at least one recipient email.")
                else:
                    try:
                        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp_pdf:
                            tmp_pdf.write(sidebar_pdf_bytes)
                            tmp_path = tmp_pdf.name

                        rec_hash = latest_res.get("audit_record", {}).get("record_hash", "N/A")
                        eval_m = latest_res.get("eval_metrics", {})
                        body_msg = (
                            f"Hello,\n\n"
                            f"Please find attached the 21 CFR Part 11 governed Clinical & Pharmacovigilance Intelligence Brief "
                            f"for {sponsor_input} ({drug_input}), generated by role '{user_role}'.\n\n"
                            f"Audit SHA-256 Hash: {rec_hash}\n"
                        )
                        try:
                            sent_count = EnterpriseEmailService.send_report(
                                recipient_string=recipient_emails,
                                attachment_path=tmp_path,
                                sender_email=sender_email,
                                app_password=app_password,
                                subject=custom_subject,
                                body=body_msg,
                            )
                        finally:
                            Path(tmp_path).unlink(missing_ok=True)

                        write_audit_log(
                            user_role=user_role,
                            query=f"Dispatched PDF Brief '{sidebar_pdf_name}' to {sent_count} recipient(s)",
                            route="GOVERNANCE_EMAIL_DISPATCH",
                            citations=eval_m.get("valid_citations", []),
                            faithfulness_score=eval_m.get("faithfulness", 0.0),
                            pii_flags=latest_res.get("pii_flags", []),
                            event_type="EMAIL_DISPATCH",
                        )
                        st.success(f"Sent to {sent_count} recipient(s) & logged!")
                    except Exception as mail_err:
                        st.error(f"Email failed: {mail_err}")
    else:
        st.caption("Run a Copilot query first to unlock Letterhead PDF export and Gmail dispatch.")

trials_df, fda_df = load_lakehouse_tables()
use_groq = (engine_mode == "Groq Cloud LLM (API Key)") and bool(api_key.strip())

st.markdown(
    """
    <style>
    [data-testid="stMetricValue"] {
        font-size: 1.35rem !important;
        white-space: normal !important;
        overflow-wrap: break-word !important;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

col1, col2, col3, col4 = st.columns([0.9, 0.9, 1.4, 1.4])
col1.metric("Governed Clinical Trials", len(trials_df))
col2.metric("FDA Safety Reports (FAERS)", len(fda_df) if user_role != "External_Auditor" else "Masked (RBAC)")
col3.metric("Active RBAC Role", user_role)
col4.metric("Synthesis Mode", "Groq Cloud (Online)" if use_groq else "Local Grounded Mode")
tab_copilot, tab_lakehouse, tab_audit = st.tabs(["🤖 Agentic Copilot", "🗄️ Governed CSV Tables", "🛡️ Compliance Audit Trail"])

with tab_copilot:
    sample_prompts = [
        f"Summarize active {sponsor_input} Phase 3 clinical trials and their target conditions.",
        f"What are the most common adverse reactions and serious safety signals reported for {drug_input} in openFDA FAERS?",
        "How many clinical trials are currently recruiting vs completed? Also check patient MRN-998877."
    ]
    selected_sample = st.selectbox("Try a sample regulated query:", ["Custom query..."] + sample_prompts)
    default_q = "" if selected_sample == "Custom query..." else selected_sample
    user_query = st.text_area("Ask the Governed AI Copilot:", value=default_q, height=90, placeholder="Ask about clinical trial protocols, trial counts, or FDA adverse events...")

    if st.button("🚀 Run Governed Agent Workflow", type="primary") and user_query.strip():
        st.session_state["last_query"] = user_query
        st.session_state["latest_result"] = run_copilot_workflow(
            user_query=user_query,
            user_role=user_role,
            trials_df=trials_df,
            fda_df=fda_df,
            api_key=api_key.strip() if use_groq else None,
            model_name=model_choice
        )
        st.session_state["signed_off_hash"] = None
        st.rerun()

    if st.session_state.get("latest_result"):
        result = st.session_state["latest_result"]
        metrics = result["eval_metrics"]

        g1, g2, g3 = st.columns(3)
        route_label = f"`{result['route']}`" + (" *(Self-Corrected)*" if result.get("self_corrected") else "")
        g1.info(f"**Agent Route:** {route_label}")

        gate_text = "PASS" if metrics["passed_gate"] else "WARN"
        score_detail = f"`{metrics['faithfulness']}` (Gate: {gate_text} | Coverage: `{metrics.get('citation_coverage', 'N/A')}`)"
        if metrics["passed_gate"]:
            g2.success(f"**Grounding Faithfulness:** {score_detail}")
        else:
            g2.warning(f"**Grounding Faithfulness:** {score_detail}")

        if result["pii_flags"]:
            g3.warning(f"**PII/PHI Redacted:** `{', '.join(result['pii_flags'])}`")
        else:
            g3.info("**PII/PHI Check:** Clean (0 leaks)")

        if metrics.get("hallucinated_citations"):
            st.error(f"🚨 Hallucinated Citations Blocked: `{', '.join(metrics['hallucinated_citations'])}`")

        st.markdown(result["answer"])

        # 21 CFR Part 11 Electronic Sign-Off Controls
        record_hash = result.get("audit_record", {}).get("record_hash", "")
        if record_hash and user_role in ("Clinical_Scientist", "Safety_Officer"):
            with st.expander("✍️ 21 CFR Part 11 Electronic Review & Sign-Off"):
                attestation = st.text_input(
                    "Regulatory Attestation Note",
                    value=f"Reviewed and verified clinical/PV synthesis by {user_role}.",
                    key="attestation_input",
                )
                if st.button("✅ Electronically Sign & Append to Audit Chain"):
                    signoff_rec = record_electronic_signoff(user_role, record_hash, attestation)
                    st.session_state["signed_off_hash"] = signoff_rec["record_hash"]
                    st.rerun()
                if st.session_state.get("signed_off_hash"):
                    st.success(f"Signed off! Appended SHA-256 block `{st.session_state['signed_off_hash'][:16]}...` to audit ledger.")

        with st.expander("🔍 View Retrieved Grounding Evidence & Citations"):
            for doc in result["retrieved_docs"]:
                st.markdown(f"**{doc['doc_id']}** | *{doc['source_type']}* | Relevance: `{doc['relevance_score']}`")
                st.caption(doc["content"])

with tab_lakehouse:
    st.subheader("📊 Lakehouse Clinical & Pharmacovigilance Telemetry")
    c_left, c_right = st.columns(2)
    with c_left:
        st.markdown("**Clinical Trials by Status**")
        if not trials_df.empty and "status" in trials_df.columns:
            st.bar_chart(trials_df["status"].value_counts())
        else:
            st.info("No clinical trial status data available.")

    with c_right:
        st.markdown("**Top Reported MedDRA Reactions (FAERS)**")
        if user_role == "External_Auditor":
            st.warning("Masked under RBAC policy (`External_Auditor`).")
        elif not fda_df.empty and "reactions" in fda_df.columns:
            rx_counts = Counter()
            for r_str in fda_df["reactions"].dropna():
                for item in [x.strip() for x in str(r_str).split(",") if x.strip()]:
                    rx_counts[item] += 1
            if rx_counts:
                rx_series = pd.Series(dict(rx_counts.most_common(8)))
                st.bar_chart(rx_series)
        else:
            st.info("No FAERS reaction data available.")

    st.divider()
    st.subheader("🌐 Discovered Sponsor & FDA Drug Product Catalog")
    catalog_rows = [
        {
            "Sponsor": sp,
            "FDA Drug Products": ", ".join(drugs),
            "Drug Count": len(drugs),
        }
        for sp, drugs in active_catalog.items()
    ]
    catalog_df = pd.DataFrame(catalog_rows)
    st.dataframe(catalog_df, use_container_width=True, hide_index=True)
    st.download_button(
        "⬇️ Download Sponsor & Drug Catalog CSV",
        catalog_df.to_csv(index=False).encode("utf-8"),
        "discovered_sponsor_drug_catalog.csv",
        "text/csv",
    )

    st.divider()
    st.subheader(f"Silver Layer CSV: {sponsor_input} ClinicalTrials.gov Protocols")
    st.dataframe(trials_df, use_container_width=True)
    st.download_button(
        "⬇️ Download Clinical Trials CSV",
        trials_df.to_csv(index=False).encode("utf-8"),
        "silver_clinical_trials.csv",
        "text/csv",
    )

    st.subheader(f"Silver Layer CSV: {drug_input} openFDA Adverse Event Reports")
    if user_role == "External_Auditor":
        st.warning("Access Denied by RBAC Policy: `External_Auditor` role cannot view `RESTRICTED_PV_DATA`.")
    else:
        st.dataframe(fda_df, use_container_width=True)
        st.download_button(
            "⬇️ Download FDA FAERS CSV",
            fda_df.to_csv(index=False).encode("utf-8"),
            "silver_fda_events.csv",
            "text/csv",
        )

with tab_audit:
    st.subheader("Immutable SHA-256 Hash-Chained Compliance Audit Trail")
    st.caption("21 CFR Part 11 / GxP Tamper-Evident Lineage Ledger (`prev_hash` → `record_hash`)")

    chain_status = verify_audit_chain()
    if chain_status["valid"]:
        st.success(f"🔐 {chain_status['message']}")
        if chain_status.get("head_hash"):
            st.code(f"Latest Chain Head SHA-256: {chain_status['head_hash']}", language="text")
    else:
        st.error(f"🚨 SECURITY ALERT: {chain_status['message']}")

    audit_file = Path("data/governance_audit.jsonl")
    if audit_file.exists():
        logs = [json.loads(line) for line in audit_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        if logs:
            audit_df = pd.DataFrame(logs).iloc[::-1]
            st.dataframe(audit_df, use_container_width=True)
            st.download_button(
                "⬇️ Download Hash-Chained Audit Log CSV",
                audit_df.to_csv(index=False).encode("utf-8"),
                "governance_audit_log.csv",
                "text/csv",
            )
    else:
        st.info("No queries executed yet. Run a query in the Copilot tab to generate a SHA-256 chained audit record.")

render_brand_footer()
