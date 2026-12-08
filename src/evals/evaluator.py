import re

def evaluate_grounding(answer: str, retrieved_docs: list[dict]) -> dict:
    if not retrieved_docs:
        return {
            "faithfulness": 0.0,
            "citation_precision": 0.0,
            "valid_citations": [],
            "passed_gate": False,
        }

    # Normalize Unicode spaces, dashes, and full-width brackets emitted by open-weight LLMs
    clean_answer = (
        answer.replace("\u202f", " ")
        .replace("\xa0", " ")
        .replace("\u2011", "-")
        .replace("\u2013", "-")
        .replace("【", "[")
        .replace("】", "]")
    )

    valid_ids = {d["doc_id"].strip() for d in retrieved_docs}
    cited_ids = {m.strip() for m in re.findall(r"\[\s*(NCT\d+|FAERS-\d+)\s*\]", clean_answer)}

    valid_citations = cited_ids.intersection(valid_ids)
    citation_precision = len(valid_citations) / len(cited_ids) if cited_ids else 0.0

    context_tokens = set(
        re.findall(r"\b[a-zA-Z]{4,}\b", " ".join(d["content"] for d in retrieved_docs).lower())
    )
    answer_tokens = set(re.findall(r"\b[a-zA-Z]{4,}\b", clean_answer.lower()))
    overlap = len(answer_tokens.intersection(context_tokens)) / max(len(answer_tokens), 1)

    faithfulness = min(1.0, round((0.5 * overlap) + (0.5 * (1.0 if valid_citations else 0.0)), 3))
    return {
        "faithfulness": faithfulness,
        "citation_precision": round(citation_precision, 3),
        "valid_citations": sorted(list(valid_citations)),
        "passed_gate": faithfulness >= 0.65,
    }
