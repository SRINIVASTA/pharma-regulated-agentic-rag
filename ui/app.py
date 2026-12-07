import sys
import json
import importlib
from pathlib import Path
sys.path.append(str(Path(__file__).resolve().parents[1]))

import streamlit as st
import pandas as pd
import src.pipelines.live_fetcher as live_fetcher
import src.rag.retriever as retriever_mod
import src.agents.copilot_agent as agent_mod

importlib.reload(live_fetcher)
importlib.reload(retriever_mod)
importlib.reload(agent_mod)

from src.pipelines.live_fetcher import (
    fetch_live_clinical_trials,
    fetch_live_fda_events,
    load_lakehouse_tables,
    TRIALS_CSV,
    FDA_CSV,
)
from src.agents.copilot_agent import run_copilot_workflow

st.set_page_config(page_title="Pharma Regulated Agentic RAG", page_icon="🧬", layout="wide")

st.title("🧬 Pharma Regulated Agentic AI & RAG Copilot")
st.caption("Governed Clinical Trials & Pharmacovigilance Intelligence | Live NIH ClinicalTrials.gov v2 + openFDA CSV Lakehouse")

with st.sidebar:
    st.header("1. Live Regulatory Data Sync")
    sponsor_choice = st.selectbox(
        "Clinical Trial Sponsor",
        ["Regeneron", "Pfizer", "Novartis", "AstraZeneca", "Roche", "Dr. Reddy's", "Sun Pharma", "Cipla", "Custom..."]
    )
    sponsor_input = st.text_input("Enter Custom Sponsor", value="") if sponsor_choice == "Custom..." else sponsor_choice

    drug_choice = st.selectbox(
        "FDA Drug Product (FAERS)",
        ["DUPIXENT", "ELIQUIS", "ENTRESTO", "TAGRISSO", "KEYTRUDA", "METFORMIN", "ATORVASTATIN", "Custom..."]
    )
    drug_input = st.text_input("Enter Custom FDA Drug", value="") if drug_choice == "Custom..." else drug_choice

    if st.button("🔄 Sync Live API Data", use_container_width=True):
        with st.spinner("Ingesting live records from ClinicalTrials.gov & openFDA..."):
            trials_msg, fda_msg = "", ""
            try:
                t_df = fetch_live_clinical_trials(sponsor=sponsor_input, limit=15)
                trials_msg = f"ClinicalTrials.gov ({sponsor_input}): +{len(t_df)} trials"
            except Exception:
                trials_msg = f"ClinicalTrials.gov ({sponsor_input}): rate-limited on cloud IP (kept CSV records)"

            try:
                f_df = fetch_live_fda_events(drug_name=drug_input, limit=15)
                fda_msg = f"openFDA FAERS ({drug_input}): +{len(f_df)} safety reports"
            except Exception as e:
                fda_msg = f"openFDA FAERS ({drug_input}): {e}"

            st.info(f"{trials_msg}\n\n{fda_msg}")

    if st.button("🗑️ Reset to Baseline CSV Data", use_container_width=True):
        if TRIALS_CSV.exists():
            TRIALS_CSV.unlink()
        if FDA_CSV.exists():
            FDA_CSV.unlink()
        st.success("Reset to default baseline CSV records!")
        st.rerun()

    st.divider()
    st.header("2. Upload Custom CSV (Optional)")
    uploaded_trials = st.file_uploader("Upload Clinical Trials CSV", type=["csv"])
    if uploaded_trials is not None:
        up_t_df = pd.read_csv(uploaded_trials, dtype=str).fillna("")
        if "classification" not in up_t_df.columns:
            up_t_df["classification"] = "PUBLIC_REGULATORY"
        up_t_df.to_csv(TRIALS_CSV, index=False)
        st.success(f"Loaded {len(up_t_df)} custom trial rows!")

    uploaded_fda = st.file_uploader("Upload Safety Events CSV", type=["csv"])
    if uploaded_fda is not None:
        up_f_df = pd.read_csv(uploaded_fda, dtype=str).fillna("")
        if "classification" not in up_f_df.columns:
            up_f_df["classification"] = "RESTRICTED_PV_DATA"
        up_f_df.to_csv(FDA_CSV, index=False)
        st.success(f"Loaded {len(up_f_df)} custom safety rows!")

    st.divider()
    st.header("3. Access Governance (RBAC)")
    user_role = st.selectbox(
        "Active User Role",
        ["Clinical_Scientist", "Safety_Officer", "External_Auditor"],
        help="External_Auditor is blocked from viewing Restricted Pharmacovigilance (FAERS) records."
    )

    st.divider()
    st.header("4. LLM Engine (Optional)")
    api_key = st.text_input("OpenAI API Key (Optional)", type="password", placeholder="Leave blank for local grounded mode")

trials_df, fda_df = load_lakehouse_tables()

col1, col2, col3, col4 = st.columns(4)
col1.metric("Governed Clinical Trials", len(trials_df))
col2.metric("FDA Safety Reports (FAERS)", len(fda_df) if user_role != "External_Auditor" else "Masked (RBAC)")
col3.metric("Active RBAC Role", user_role)
col4.metric("PII/PHI Guardrails", "Active (Auto-Redact)")

tab_copilot, tab_lakehouse, tab_audit = st.tabs(["🤖 Agentic Copilot", "🗄️ Governed CSV Tables", "🛡️ Compliance Audit Trail"])

with tab_copilot:
    sample_prompts = [
        "Summarize active Phase 3 clinical trials and their target conditions.",
        "What are the most common adverse reactions reported in openFDA FAERS?",
        "How many clinical trials are currently recruiting vs completed? Also check patient MRN-998877."
    ]
    selected_sample = st.selectbox("Try a sample regulated query:", ["Custom query..."] + sample_prompts)
    default_q = "" if selected_sample == "Custom query..." else selected_sample
    user_query = st.text_area("Ask the Governed AI Copilot:", value=default_q, height=90, placeholder="Ask about clinical trial protocols, trial counts, or FDA adverse events...")

    if st.button("🚀 Run Governed Agent Workflow", type="primary") and user_query.strip():
        result = run_copilot_workflow(
            user_query=user_query,
            user_role=user_role,
            trials_df=trials_df,
            fda_df=fda_df,
            api_key=api_key.strip() or None
        )

        g1, g2, g3 = st.columns(3)
        g1.info(f"**Agent Route:** `{result['route']}`")
        g2.success(f"**Grounding Faithfulness:** `{result['eval_metrics']['faithfulness']}` (Gate: {'PASS' if result['eval_metrics']['passed_gate'] else 'WARN'})")
        if result["pii_flags"]:
            g3.warning(f"**PII/PHI Redacted:** `{', '.join(result['pii_flags'])}`")
        else:
            g3.info("**PII/PHI Check:** Clean (0 leaks)")

        st.markdown(result["answer"])

        with st.expander("🔍 View Retrieved Grounding Evidence & Citations"):
            for doc in result["retrieved_docs"]:
                st.markdown(f"**{doc['doc_id']}** | *{doc['source_type']}* | Relevance: `{doc['relevance_score']}`")
                st.caption(doc["content"])

with tab_lakehouse:
    st.subheader("Silver Layer CSV: ClinicalTrials.gov Protocols")
    st.dataframe(trials_df, use_container_width=True)
    st.download_button(
        "⬇️ Download Clinical Trials CSV",
        trials_df.to_csv(index=False).encode("utf-8"),
        "silver_clinical_trials.csv",
        "text/csv"
    )

    st.subheader("Silver Layer CSV: openFDA Adverse Event Reports")
    if user_role == "External_Auditor":
        st.warning("Access Denied by RBAC Policy: `External_Auditor` role cannot view `RESTRICTED_PV_DATA`.")
    else:
        st.dataframe(fda_df, use_container_width=True)
        st.download_button(
            "⬇️ Download FDA FAERS CSV",
            fda_df.to_csv(index=False).encode("utf-8"),
            "silver_fda_events.csv",
            "text/csv"
        )

with tab_audit:
    st.subheader("Immutable AI Governance & Lineage Log")
    audit_file = Path("data/governance_audit.jsonl")
    if audit_file.exists():
        logs = [json.loads(line) for line in audit_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        if logs:
            audit_df = pd.DataFrame(logs).iloc[::-1]
            st.dataframe(audit_df, use_container_width=True)
            st.download_button(
                "⬇️ Download Audit Log CSV",
                audit_df.to_csv(index=False).encode("utf-8"),
                "governance_audit_log.csv",
                "text/csv"
            )
    else:
        st.info("No queries executed yet. Run a query in the Copilot tab to generate an immutable audit record.")
