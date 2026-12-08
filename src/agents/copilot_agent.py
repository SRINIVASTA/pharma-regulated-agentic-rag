import os
import pandas as pd
from openai import OpenAI
from src.governance.guardrails import redact_pii_phi, check_rbac_access, write_audit_log
from src.rag.retriever import GovernedHybridRetriever
from src.evals.evaluator import evaluate_grounding

def route_intent(query: str) -> str:
    q = query.lower()
    sql_keywords = ["how many", "count", "breakdown", "statistics", "phase", "status", "summary metrics"]
    if any(k in q for k in sql_keywords):
        return "HYBRID_SQL_AND_RAG"
    return "RAG_EVIDENCE_SYNTHESIS"

def run_copilot_workflow(
    user_query: str,
    user_role: str,
    trials_df: pd.DataFrame,
    fda_df: pd.DataFrame,
    api_key: str | None = None,
    model_name: str = "llama-3.3-70b-versatile"
) -> dict:
    sanitized_query, pii_flags = redact_pii_phi(user_query)
    allow_pv = check_rbac_access(user_role, "RESTRICTED_PV_DATA")
    effective_fda_df = fda_df if allow_pv else pd.DataFrame()
    route = route_intent(sanitized_query)

    sql_summary = ""
    if not trials_df.empty:
        status_counts = trials_df["status"].value_counts().to_dict()
        phase_counts = trials_df["phases"].value_counts().to_dict()
        sql_summary = f"Live Clinical Trials Count: {len(trials_df)} | Statuses: {status_counts} | Phases: {phase_counts}."
    if allow_pv and not effective_fda_df.empty:
        serious_counts = effective_fda_df["serious"].value_counts().to_dict()
        sql_summary += f" | FDA Safety Reports: {len(effective_fda_df)} ({serious_counts})."

    retriever = GovernedHybridRetriever(trials_df, effective_fda_df, allow_restricted=allow_pv)
    retrieved_docs = retriever.retrieve(sanitized_query, top_k=4)

    effective_key = api_key or os.getenv("GROQ_API_KEY")
    if effective_key and retrieved_docs:
        client = OpenAI(
            api_key=effective_key,
            base_url="https://groq.com"
        )
        evidence_block = "\n\n".join(d["content"] for d in retrieved_docs)
        system_prompt = (
            "You are a Regulated Pharmaceutical & Clinical AI Copilot. Answer ONLY using the provided evidence. "
            "Every claim MUST end with an inline citation using the exact document ID in brackets, e.g., [NCT01234567] or [FAERS-12345]. "
            "Never invent clinical data."
        )
        user_prompt = f"SQL Lakehouse Metrics: {sql_summary}\n\nRetrieved Evidence:\n{evidence_block}\n\nQuestion: {sanitized_query}"
        completion = client.chat.completions.create(
            model=model_name,
            temperature=0.0,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ]
        )
        answer = completion.choices[0].message.content
    else:
        if not retrieved_docs:
            answer = "No governed records found in the lakehouse. Click 'Sync Selected Sponsor & Drug' in the sidebar first."
        else:
            bullets = [f"- **{d['title']}** ({d['source_type']}): {d['content'][:260]}... [{d['doc_id']}]" for d in retrieved_docs]
            answer = (
                f"### Governed Evidence Summary ({route})\n"
                f"**Lakehouse Telemetry:** {sql_summary}\n\n"
                + "\n".join(bullets)
            )
            if not allow_pv:
                answer += "\n\n*Note: Restricted Pharmacovigilance (FAERS) records were masked under RBAC policy for your role.*"

    eval_metrics = evaluate_grounding(answer, retrieved_docs)
    audit_record = write_audit_log(
        user_role=user_role,
        query=sanitized_query,
        route=route,
        citations=eval_metrics["valid_citations"],
        faithfulness_score=eval_metrics["faithfulness"],
        pii_flags=pii_flags
    )

    return {
        "answer": answer,
        "route": route,
        "pii_flags": pii_flags,
        "rbac_pv_allowed": allow_pv,
        "retrieved_docs": retrieved_docs,
        "eval_metrics": eval_metrics,
        "audit_record": audit_record
    }
