import re
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

CLINICAL_SYNONYMS = {
    "side effects": "adverse reactions events toxicity",
    "adverse events": "reactions serious outcome",
    "heart attack": "myocardial infarction cardiac",
    "stroke": "cerebrovascular accident haemorrhage",
    "high blood pressure": "hypertension",
    "liver": "hepatic transaminases hepatotoxicity",
    "kidney": "renal nephropathy egfr",
    "skin": "dermatitis psoriasis rash erythema",
    "eye": "conjunctivitis blepharitis keratitis ocular",
    "cancer": "carcinoma myeloma nsclc oncology tumor",
}


class GovernedHybridRetriever:
    def __init__(self, trials_df: pd.DataFrame, fda_df: pd.DataFrame, allow_restricted: bool = True):
        self.docs = []
        if trials_df is not None and not trials_df.empty:
            for idx, row in trials_df.iterrows():
                doc_id = str(row.get("nct_id") or row.get("trial_id") or f"TRIAL-{idx + 1}").strip()
                title = str(row.get("title", "Untitled Clinical Protocol")).strip()
                sponsor = str(row.get("sponsor", "N/A")).strip()
                status = str(row.get("status", "UNKNOWN")).strip()
                phases = str(row.get("phases", "N/A")).strip()
                conditions = str(row.get("conditions", "N/A")).strip()
                summary = str(row.get("summary", ""))[:600].strip()

                self.docs.append({
                    "doc_id": doc_id,
                    "source_type": "ClinicalTrials.gov",
                    "classification": str(row.get("classification", "PUBLIC_REGULATORY")),
                    "title": title,
                    "content": (
                        f"[{doc_id}] Sponsor: {sponsor} | Title: {title} | "
                        f"Status: {status} | Phase: {phases} | Conditions: {conditions} | "
                        f"Summary: {summary}"
                    ),
                })

        if allow_restricted and fda_df is not None and not fda_df.empty:
            for idx, row in fda_df.iterrows():
                raw_id = str(row.get("safety_report_id") or row.get("report_id") or f"{idx + 1}").strip()
                doc_id = raw_id if raw_id.upper().startswith("FAERS-") else f"FAERS-{raw_id}"
                drug = str(row.get("drug_name", "UNKNOWN")).strip()
                rx_date = str(row.get("receive_date", "N/A")).strip()
                serious = str(row.get("serious", "Unknown")).strip()
                reactions = str(row.get("reactions", "None listed")).strip()

                self.docs.append({
                    "doc_id": doc_id,
                    "source_type": "openFDA FAERS",
                    "classification": str(row.get("classification", "RESTRICTED_PV_DATA")),
                    "title": f"FDA Safety Report {raw_id} ({drug})",
                    "content": (
                        f"[{doc_id}] Drug: {drug} | Date: {rx_date} | "
                        f"Serious: {serious} | Reported Reactions: {reactions}"
                    ),
                })

    @staticmethod
    def _expand_clinical_query(query: str) -> str:
        expanded = query
        q_lower = query.lower()
        for phrase, synonyms in CLINICAL_SYNONYMS.items():
            if phrase in q_lower:
                expanded += f" {synonyms}"
        return expanded

    def retrieve(self, query: str, top_k: int = 5) -> list[dict]:
        if not self.docs:
            return []

        expanded_query = self._expand_clinical_query(query)
        corpus = [d["content"] for d in self.docs]

        # 1. Word-level TF-IDF
        word_vec = TfidfVectorizer(stop_words="english")
        word_matrix = word_vec.fit_transform(corpus)
        word_scores = cosine_similarity(word_vec.transform([expanded_query]), word_matrix).flatten()

        # 2. Character n-gram TF-IDF for typo & drug-suffix resilience (e.g., "-mab", "-nib")
        char_vec = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
        char_matrix = char_vec.fit_transform(corpus)
        char_scores = cosine_similarity(char_vec.transform([expanded_query]), char_matrix).flatten()

        scores = (0.7 * word_scores) + (0.3 * char_scores)

        # 3. Domain & Exact ID Boosting
        q_upper = query.upper()
        for idx, doc in enumerate(self.docs):
            if doc["doc_id"].upper() in q_upper:
                scores[idx] += 1.0
            if "SERIOUS" in q_upper and "SERIOUS: YES" in doc["content"].upper():
                scores[idx] += 0.25
            if "RECRUITING" in q_upper and "STATUS: RECRUITING" in doc["content"].upper():
                scores[idx] += 0.20

        if scores.max() <= 0.01:
            return [{**doc, "relevance_score": 0.0} for doc in self.docs[:top_k]]

        ranked_indices = list(scores.argsort()[::-1])

        # 4. Source-Balanced Selection: ensure cross-source coverage when both Trials & FAERS exist
        selected_indices = []
        trial_indices = [i for i in ranked_indices if self.docs[i]["source_type"] == "ClinicalTrials.gov" and scores[i] > 0.01]
        faers_indices = [i for i in ranked_indices if self.docs[i]["source_type"] == "openFDA FAERS" and scores[i] > 0.01]

        if trial_indices and faers_indices and top_k >= 2:
            selected_indices.append(trial_indices[0])
            selected_indices.append(faers_indices[0])

        for idx in ranked_indices:
            if len(selected_indices) >= top_k:
                break
            if idx in selected_indices:
                continue
            if scores[idx] <= 0.01 and selected_indices:
                continue
            selected_indices.append(idx)

        results = []
        for idx in selected_indices[:top_k]:
            item = self.docs[idx].copy()
            item["relevance_score"] = round(float(scores[idx]), 3)
            results.append(item)
        return results
