import re
from collections import Counter
import requests
import pandas as pd
from src.governance.guardrails import redact_pii_phi, check_rbac_access, write_audit_log
from src.rag.retriever import GovernedHybridRetriever
from src.evals.evaluator import evaluate_grounding


def route_intent(query: str) -> str:
    q = query.lower()
    pv_keywords = ["adverse", "safety", "reaction", "reactions", "serious", "side effect", "faers", "signal", "toxicity"]
    sql_keywords = ["how many", "count", "breakdown", "statistics", "phase", "status", "summary metrics"]

    if any(k in q for k in pv_keywords):
        return "PHARMACOVIGILANCE_SIGNAL_ANALYSIS"
    if any(k in q for k in sql_keywords):
        return "HYBRID_SQL_AND_RAG"
    return "RAG_EVIDENCE_SYNTHESIS"


def _normalize_citations(text: str) -> str:
    return (
        text.replace("\u202f", " ")
        .replace("\xa0", " ")
        .replace("\u2011", "-")
        .replace("【", "[")
        .replace("】", "]")
    )


def _compute_pv_signal_telemetry(fda_df: pd.DataFrame) -> str:
    if fda_df.empty:
        return ""
    total = len(fda_df)
    serious_count = int((fda_df["serious"].str.lower() == "yes").sum())
    serious_pct = round((serious_count / total) * 100, 1)

    reaction_counter = Counter()
    for rx_str in fda_df["reactions"].dropna():
        for rx in [r.strip() for r in str(rx_str).split(",") if r.strip()]:
            reaction_counter[rx] += 1

    top_rx = ", ".join(f"{name} ({cnt})" for name, cnt in reaction_counter.most_common(5)) or "None reported"
    return (
        f"PV Signal Telemetry: Total FAERS Reports={total} | "
        f"Serious Cases={serious_count}/{total} ({serious_pct}%) | "
        f"Top MedDRA Reactions: {top_rx}."
    )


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


def _call_groq_llm(api_key: str, model_name: str, system_prompt: str, user_prompt: str) -> str:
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
    raw_content = resp.json()["choices"][0]["message"]["content"]
    return _normalize_citations(raw_content)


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

    sql_parts = []
    if not trials_df.empty:
        status_counts = trials_df["status"].value_counts().to_dict()
        phase_counts = trials_df["phases"].value_counts().to_dict()
        sql_parts.append(f"Live Clinical Trials Count: {len(trials_df)} | Statuses: {status_counts} | Phases: {phase_counts}.")
    if allow_pv and not effective_fda_df.empty:
        serious_counts = effective_fda_df["serious"].value_counts().to_dict()
        sql_parts.append(f"FDA Safety Reports: {len(effective_fda_df)} ({serious_counts}).")
        if route == "PHARMACOVIGILANCE_SIGNAL_ANALYSIS":
            sql_parts.append(_compute_pv_signal_telemetry(effective_fda_df))
    sql_summary = " | ".join(sql_parts)

    retriever = GovernedHybridRetriever(trials_df, effective_fda_df, allow_restricted=allow_pv)
    retrieved_docs = retriever.retrieve(sanitized_query, top_k=5)
    allowed_ids = [d["doc_id"] for d in retrieved_docs]

    self_corrected = False
    if api_key and retrieved_docs:
        try:
            evidence_block = "\n\n".join(d["content"] for d in retrieved_docs)
            system_prompt = (
                "You are a Regulated Pharmaceutical & Clinical AI Copilot. Answer ONLY using the provided evidence. "
                "CRITICAL CITATION RULES:\n"
                "1. Use standard ASCII square brackets ONLY (e.g., [NCT01234567] or [FAERS-12345]). NEVER use 【】.\n"
                "2. End EVERY single sentence with its supporting source ID in square brackets.\n"
                f"3. Only cite from these exact retrieved IDs: {', '.join(allowed_ids)}.\n"
                "4. Never invent clinical data, dates, or counts."
            )
            user_prompt = f"SQL Lakehouse Metrics: {sql_summary}\n\nRetrieved Evidence:\n{evidence_block}\n\nQuestion: {sanitized_query}"

            answer = _call_groq_llm(api_key, model_name, system_prompt, user_prompt)
            eval_metrics = evaluate_grounding(answer, retrieved_docs)

            # Self-correcting faithfulness reflection pass if gate fails or citations are hallucinated
            if not eval_metrics["passed_gate"]:
                repair_prompt = (
                    f"{user_prompt}\n\n"
                    f"PREVIOUS DRAFT FAILED COMPLIANCE GATE (Faithfulness={eval_metrics['faithfulness']}, "
                    f"Hallucinated={eval_metrics.get('hallucinated_citations', [])}).\n"
                    f"Rewrite the answer strictly using ONLY facts from the evidence above, and attach a valid "
                    f"ASCII bracket citation from [{', '.join(allowed_ids)}] to EVERY sentence."
                )
                repaired_answer = _call_groq_llm(api_key, model_name, system_prompt, repair_prompt)
                repaired_metrics = evaluate_grounding(repaired_answer, retrieved_docs)
                if repaired_metrics["faithfulness"] >= eval_metrics["faithfulness"]:
                    answer = repaired_answer
                    eval_metrics = repaired_metrics
                    self_corrected = True

            if not allow_pv:
                answer += "\n\n*Note: Restricted Pharmacovigilance (FAERS) records were masked under RBAC policy for your role.*"
        except Exception as e:
            answer = _build_local_fallback(
                route,
                sql_summary,
                retrieved_docs,
                allow_pv,
                warning_note=f"Groq API Fallback Triggered ({e}). Showing Local Grounded Mode output."
            )
            eval_metrics = evaluate_grounding(answer, retrieved_docs)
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
        "self_corrected": self_corrected,
        "retrieved_docs": retrieved_docs,
        "eval_metrics": eval_metrics,
        "audit_record": audit_record
    }
