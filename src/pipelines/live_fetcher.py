import requests
import pandas as pd
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path("data")
TRIALS_CSV = DATA_DIR / "silver_clinical_trials.csv"
FDA_CSV = DATA_DIR / "silver_fda_events.csv"
HEADERS = {"User-Agent": "Mozilla/5.0 (PharmaRegulatedAgenticRAG/1.0)"}

def _seed_fallback_data():
    """Creates initial governed CSV tables so the app works immediately even if external APIs rate-limit cloud IPs."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    now_utc = datetime.now(timezone.utc).isoformat()

    if not TRIALS_CSV.exists():
        trials_seed = pd.DataFrame([
            {
                "nct_id": "NCT05912348",
                "sponsor": "Regeneron",
                "title": "Study of Dupilumab in Adult Patients With Moderate-to-Severe Atopic Dermatitis",
                "status": "RECRUITING",
                "phases": "PHASE3",
                "conditions": "Atopic Dermatitis",
                "summary": "A randomized, double-blind, placebo-controlled Phase 3 study evaluating long-term efficacy and safety of dupilumab.",
                "last_updated": "2026-11-15",
                "ingested_at_utc": now_utc,
                "classification": "PUBLIC_REGULATORY"
            },
            {
                "nct_id": "NCT05844120",
                "sponsor": "Regeneron",
                "title": "Efficacy and Safety of Cemiplimab Combination Therapy in Advanced Non-Small Cell Lung Cancer",
                "status": "ACTIVE_NOT_RECRUITING",
                "phases": "PHASE3",
                "conditions": "Non-Small Cell Lung Cancer",
                "summary": "Multi-center Phase 3 trial assessing overall survival and progression-free survival with cemiplimab.",
                "last_updated": "2026-10-28",
                "ingested_at_utc": now_utc,
                "classification": "PUBLIC_REGULATORY"
            },
            {
                "nct_id": "NCT05700912",
                "sponsor": "Regeneron",
                "title": "Long-Term Extension Study of Dupilumab in Pediatric Eosinophilic Esophagitis",
                "status": "COMPLETED",
                "phases": "PHASE3",
                "conditions": "Eosinophilic Esophagitis",
                "summary": "Open-label extension evaluating histologic remission and dysphagia symptom scores.",
                "last_updated": "2026-09-10",
                "ingested_at_utc": now_utc,
                "classification": "PUBLIC_REGULATORY"
            }
        ])
        trials_seed.to_csv(TRIALS_CSV, index=False)

    if not FDA_CSV.exists():
        fda_seed = pd.DataFrame([
            {
                "safety_report_id": "23948102",
                "drug_name": "DUPIXENT",
                "receive_date": "20261102",
                "serious": "Non-Serious",
                "reactions": "Injection site erythema, Conjunctivitis, Pruritus",
                "outcome": "1",
                "ingested_at_utc": now_utc,
                "classification": "RESTRICTED_PV_DATA"
            },
            {
                "safety_report_id": "23951244",
                "drug_name": "DUPIXENT",
                "receive_date": "20261114",
                "serious": "Yes",
                "reactions": "Hypersensitivity, Arthralgia, Dry eye",
                "outcome": "2",
                "ingested_at_utc": now_utc,
                "classification": "RESTRICTED_PV_DATA"
            }
        ])
        fda_seed.to_csv(FDA_CSV, index=False)

def fetch_live_clinical_trials(sponsor: str = "Regeneron", limit: int = 15) -> pd.DataFrame:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    url = "https://clinicaltrials.gov"
    params = {
        "query.spons": sponsor,
        "pageSize": limit,
        "sort": "LastUpdatePostDate:desc",
        "format": "json"
    }
    resp = requests.get(url, params=params, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    if not resp.text.strip():
        raise ValueError("ClinicalTrials.gov returned an empty response.")
    studies = resp.json().get("studies", [])

    rows = []
    now_utc = datetime.now(timezone.utc).isoformat()
    for s in studies:
        proto = s.get("protocolSection", {})
        ident = proto.get("identificationModule", {})
        status = proto.get("statusModule", {})
        design = proto.get("designModule", {})
        cond = proto.get("conditionsModule", {})
        desc = proto.get("descriptionModule", {})

        rows.append({
            "nct_id": ident.get("nctId", "UNKNOWN"),
            "sponsor": sponsor,
            "title": ident.get("briefTitle", ""),
            "status": status.get("overallStatus", "UNKNOWN"),
            "phases": ", ".join(design.get("phases", ["N/A"])),
            "conditions": ", ".join(cond.get("conditions", [])),
            "summary": desc.get("briefSummary", "No summary provided."),
            "last_updated": status.get("lastUpdatePostDateStruct", {}).get("date", ""),
            "ingested_at_utc": now_utc,
            "classification": "PUBLIC_REGULATORY"
        })

    new_df = pd.DataFrame(rows)
    if not new_df.empty:
        if TRIALS_CSV.exists():
            existing = pd.read_csv(TRIALS_CSV, dtype=str)
            combined = pd.concat([existing, new_df], ignore_index=True).drop_duplicates(subset=["nct_id"], keep="last")
        else:
            combined = new_df
        combined.to_csv(TRIALS_CSV, index=False)
    return new_df

def fetch_live_fda_events(drug_name: str = "DUPIXENT", limit: int = 15) -> pd.DataFrame:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    url = "https://fda.gov"
    params = {
        "search": f'patient.drug.medicinalproduct:"{drug_name}"',
        "limit": limit
    }
    resp = requests.get(url, params=params, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    if not resp.text.strip():
        raise ValueError("openFDA returned an empty response.")
    results = resp.json().get("results", [])

    rows = []
    now_utc = datetime.now(timezone.utc).isoformat()
    for r in results:
        patient = r.get("patient", {})
        reactions = [rx.get("reactionmeddrapt", "") for rx in patient.get("reaction", [])]
        outcomes = [str(rx.get("reactionoutcome", "")) for rx in patient.get("reaction", [])]
        rows.append({
            "safety_report_id": str(r.get("safetyreportid", "")),
            "drug_name": drug_name.upper(),
            "receive_date": str(r.get("receivedate", "")),
            "serious": "Yes" if str(r.get("serious")) == "1" else "Non-Serious",
            "reactions": ", ".join(filter(None, reactions)),
            "outcome": ", ".join(filter(None, outcomes)),
            "ingested_at_utc": now_utc,
            "classification": "RESTRICTED_PV_DATA"
        })

    new_df = pd.DataFrame(rows)
    if not new_df.empty:
        if FDA_CSV.exists():
            existing = pd.read_csv(FDA_CSV, dtype=str)
            combined = pd.concat([existing, new_df], ignore_index=True).drop_duplicates(subset=["safety_report_id"], keep="last")
        else:
            combined = new_df
        combined.to_csv(FDA_CSV, index=False)
    return new_df

def load_lakehouse_tables() -> tuple[pd.DataFrame, pd.DataFrame]:
    _seed_fallback_data()
    trials = pd.read_csv(TRIALS_CSV, dtype=str).fillna("")
    fda = pd.read_csv(FDA_CSV, dtype=str).fillna("")
    if not trials.empty and "last_updated" in trials.columns:
        trials = trials.sort_values("last_updated", ascending=False)
    if not fda.empty and "receive_date" in fda.columns:
        fda = fda.sort_values("receive_date", ascending=False)
    return trials, fda
