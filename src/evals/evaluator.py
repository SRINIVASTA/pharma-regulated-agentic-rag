import re

STOPWORDS = {
    "this", "that", "with", "from", "have", "were", "been", "their", "there",
    "which", "about", "into", "more", "other", "such", "than", "also", "only",
    "study", "trial", "trials", "clinical", "patient", "patients", "drug", "drugs",
    "sponsor", "title", "status", "phase", "phases", "conditions", "summary",
}


def evaluate_grounding(answer: str, retrieved_docs: list[dict]) -> dict:
    if not retrieved_docs or not answer.strip():
        return {
            "faithfulness": 0.0,
            "citation_precision": 0.0,
            "citation_coverage": 0.0,
            "valid_citations": [],
            "hallucinated_citations": [],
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

    valid_ids = {str(d["doc_id"]).strip() for d in retrieved_docs if d.get("doc_id")}

    # Extract all bracketed IDs (supports NCT..., FAERS-..., and custom CSV IDs)
    raw_brackets = re.findall(r"\[\s*([A-Za-z0-9_-]+)\s*\]", clean_answer)
    # Filter to likely document IDs (alphanumeric with digits or matching valid_ids)
    cited_ids = {
        b for b in raw_brackets
        if b in valid_ids or re.match(r"^(?:NCT|FAERS-|[A-Z]+-\d+)", b, re.IGNORECASE)
    }

    valid_citations = cited_ids.intersection(valid_ids)
    hallucinated_citations = cited_ids - valid_ids
    citation_precision = len(valid_citations) / len(cited_ids) if cited_ids else 0.0

    # 1. Domain-filtered lexical overlap
    context_text = " ".join(str(d.get("content", "")) for d in retrieved_docs).lower()
    context_tokens = {
        t for t in re.findall(r"\b[a-zA-Z]{4,}\b", context_text) if t not in STOPWORDS
    }
    answer_without_ids = re.sub(r"\[[^\]]+\]", "", clean_answer).lower()
    answer_tokens = {
        t for t in re.findall(r"\b[a-zA-Z]{4,}\b", answer_without_ids) if t not in STOPWORDS
    }
    lexical_overlap = (
        len(answer_tokens.intersection(context_tokens)) / len(answer_tokens)
        if answer_tokens
        else 0.0
    )

    # 2. Sentence-level citation coverage
    sentences = [s.strip() for s in re.split(r"(?<=[.!?])\s+", clean_answer) if len(s.strip()) > 15]
    cited_sentences = [
        s for s in sentences if any(f"[{vid}]" in s for vid in valid_citations)
    ]
    citation_coverage = len(cited_sentences) / len(sentences) if sentences else (1.0 if valid_citations else 0.0)

    # Composite GxP Grounding Faithfulness Score
    faithfulness = min(
        1.0,
        round(
            (0.45 * lexical_overlap)
            + (0.35 * citation_precision)
            + (0.20 * citation_coverage),
            3,
        ),
    )

    return {
        "faithfulness": faithfulness,
        "citation_precision": round(citation_precision, 3),
        "citation_coverage": round(citation_coverage, 3),
        "valid_citations": sorted(list(valid_citations)),
        "hallucinated_citations": sorted(list(hallucinated_citations)),
        "passed_gate": faithfulness >= 0.65 and len(hallucinated_citations) == 0,
    }
