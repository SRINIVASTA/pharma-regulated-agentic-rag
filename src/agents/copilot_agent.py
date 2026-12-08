import requests
import pandas as pd
from src.governance.guardrails import redact_pii_phi, check_rbac_access, write_audit_log
from src.rag.retriever import GovernedHybridRetriever
from src.evals.evaluator import evaluate_grounding

def route_intent(query: str) -> str:
    q = query.lower()
    sql_keywords = ["how many", "count", "breakdown", "statistics", "phase", "status", "summary metrics"]
    if any(k in q for k in sql_keywords):
        return "HYBRID_SQL_AND_RAG"
    return "RAG_EVIDENCE_SYNTHESIS"

def _build_local_fallback(route: str, sql_summary: str, retrieved_docs: list[dict], allow_pv: bool, warning_note: str = "") -> str:
    if not retrieved_docs:
        return "No governed records found in the lakehouse. Click 'Sync Selected Sponsor & Drug' in the sidebar first."
    bullets = [f"- **{d['title']}** ({d['source_type']}): {d['content'][:260]}... [{d['doc_id']}]" for d in retrieved_docs]
    prefix = f"> ⚠️ *{warning_note}*\n\n" if warning_note else ""
    answer = (
        f"{prefix}### Governed Evidence Summary ({route})\n"
        f"**Lakehouse Telemetry:** {sql_summary}\n\n"
        + "\n".join(bullets)
    )
    if not allow_pv:
        answer += "\n\n*Note: Restricted Pharmacovigilance (FAERS) records were masked under RBAC policy for your role.*"
    return answer

def run_copilot_workflow(
    user_query: str,
    user_role: str,
    trials_df: pd.DataFrame,
    fda_df: pd.DataFrame,
    api_key: str | None = None,
    model_name: str = "openai/gpt-oss-120b"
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

    if api_key and retrieved_docs:
        try:
            evidence_block = "\n\n".join(d["content"] for d in retrieved_docs)
            system_prompt = (
                "You are a Regulated Pharmaceutical & Clinical AI Copilot. Answer ONLY using the provided evidence. "
                "Every claim MUST end with an inline citation using the exact document ID in brackets, e.g., [NCT01234567] or [FAERS-12345]. "
                "Never invent clinical data."
            )
            user_prompt = f"SQL Lakehouse Metrics: {sql_summary}\n\nRetrieved Evidence:\n{evidence_block}\n\nQuestion: {sanitized_query}"

            resp = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key.strip()}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model_name,
                    "temperature": 0.1,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": user_prompt},
                    ],
                },
                timeout=25,
            )
            if not resp.ok:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:250]}")

            answer = resp.json()["choices"][0]["message"]["content"]
        except Exception as e:
            answer = _build_local_fallback(
                route,
                sql_summary,
                retrieved_docs,
                allow_pv,
                warning_note=f"Groq API Fallback Triggered ({e}). Showing Local Grounded Mode output."
            )
    else:
        answer = _build_local_fallback(route, sql_summary, retrieved_docs, allow_pv)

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
