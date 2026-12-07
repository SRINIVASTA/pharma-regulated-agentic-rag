import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

class GovernedHybridRetriever:
    def __init__(self, trials_df: pd.DataFrame, fda_df: pd.DataFrame, allow_restricted: bool = True):
        self.docs = []
        for _, row in trials_df.iterrows():
            self.docs.append({
                "doc_id": row["nct_id"],
                "source_type": "ClinicalTrials.gov",
                "classification": row.get("classification", "PUBLIC_REGULATORY"),
                "title": row["title"],
                "content": (
                    f"[{row['nct_id']}] Title: {row['title']} | Status: {row['status']} | "
                    f"Phase: {row['phases']} | Conditions: {row['conditions']} | "
                    f"Summary: {str(row['summary'])[:600]}"
                ),
            })

        if allow_restricted:
            for _, row in fda_df.iterrows():
                self.docs.append({
                    "doc_id": f"FAERS-{row['safety_report_id']}",
                    "source_type": "openFDA FAERS",
                    "classification": row.get("classification", "RESTRICTED_PV_DATA"),
                    "title": f"FDA Safety Report {row['safety_report_id']} ({row['drug_name']})",
                    "content": (
                        f"[FAERS-{row['safety_report_id']}] Drug: {row['drug_name']} | "
                        f"Date: {row['receive_date']} | Serious: {row['serious']} | "
                        f"Reported Reactions: {row['reactions']}"
                    ),
                })

    def retrieve(self, query: str, top_k: int = 4) -> list[dict]:
        if not self.docs:
            return []
        corpus = [d["content"] for d in self.docs]
        vectorizer = TfidfVectorizer(stop_words="english")
        tfidf_matrix = vectorizer.fit_transform(corpus)
        query_vec = vectorizer.transform([query])
        scores = cosine_similarity(query_vec, tfidf_matrix).flatten()

        q_upper = query.upper()
        for idx, doc in enumerate(self.docs):
            if doc["doc_id"].upper() in q_upper:
                scores[idx] += 1.0

        ranked_indices = scores.argsort()[::-1][:top_k]
        results = []
        for idx in ranked_indices:
            if scores[idx] <= 0.0 and results:
                continue
            item = self.docs[idx].copy()
            item["relevance_score"] = round(float(scores[idx]), 3)
            results.append(item)
        return results
