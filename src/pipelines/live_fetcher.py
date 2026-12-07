import requests
import pandas as pd
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path("data")
TRIALS_CSV = DATA_DIR / "silver_clinical_trials.csv"
FDA_CSV = DATA_DIR / "silver_fda_events.csv"
HEADERS = {"User-Agent": "Mozilla/5.0 (PharmaRegulatedAgenticRAG/1.0)"}

COMPANY_DRUG_MAP = {
    "Regeneron": ["DUPIXENT", "EYLEA", "LIBTAYO"],
    "Pfizer": ["ELIQUIS", "PAXLOVID", "IBRANCE"],
    "Novartis": ["ENTRESTO", "COSENTYX", "KISQALI"],
    "Roche": ["OCREVUS", "TECENTRIQ", "HEMLIBRA"],
    "Dr. Reddy's": ["METFORMIN", "ATORVASTATIN", "OMEPRAZOLE"],
    "Sun Pharma": ["ATORVASTATIN", "METFORMIN", "PANTOPRAZOLE"],
    "AstraZeneca": ["TAGRISSO", "FARXIGA", "IMFINZI"],
}

FALLBACK_TRIALS = {
    "Regeneron": [
        ("NCT05912348", "Study of Dupilumab in Adult Patients With Moderate-to-Severe Atopic Dermatitis", "RECRUITING", "PHASE3", "Atopic Dermatitis", "Randomized Phase 3 study evaluating long-term efficacy and safety of dupilumab."),
        ("NCT05844120", "Efficacy and Safety of Cemiplimab Combination Therapy in Advanced NSCLC", "ACTIVE_NOT_RECRUITING", "PHASE3", "Non-Small Cell Lung Cancer", "Multi-center Phase 3 trial assessing overall survival with cemiplimab."),
    ],
    "Pfizer": [
        ("NCT06011234", "Phase 3 Study of Apixaban (Eliquis) for Thromboprophylaxis in High-Risk Patients", "RECRUITING", "PHASE3", "Venous Thromboembolism", "Evaluating efficacy and bleeding safety profile of apixaban."),
        ("NCT05988711", "Nirmatrelvir/Ritonavir (Paxlovid) Post-Exposure Prophylaxis Trial", "COMPLETED", "PHASE3", "COVID-19", "Randomized double-blind trial evaluating symptomatic infection prevention."),
    ],
    "Novartis": [
        ("NCT05722310", "Sacubitril/Valsartan (Entresto) Long-Term Heart Failure Outcomes Study", "RECRUITING", "PHASE3", "Heart Failure", "Assessing cardiovascular mortality and heart failure hospitalization."),
        ("NCT05699104", "Secukinumab (Cosentyx) Efficacy in Active Psoriatic Arthritis", "COMPLETED", "PHASE3", "Psoriatic Arthritis", "Phase 3 evaluation of ACR50 response and radiographic progression."),
    ],
    "Roche": [
        ("NCT05811022", "Ocrelizumab (Ocrevus) High-Dose Study in Relapsing Multiple Sclerosis", "RECRUITING", "PHASE3", "Multiple Sclerosis", "Evaluating disability progression reduction with ocrelizumab."),
        ("NCT05744901", "Atezolizumab (Tecentriq) Adjuvant Therapy in Resected Lung Cancer", "ACTIVE_NOT_RECRUITING", "PHASE3", "Non-Small Cell Lung Cancer", "Disease-free survival analysis in PD-L1 positive patients."),
    ],
    "Dr. Reddy's": [
        ("NCT05510293", "Bioequivalence and Extended-Release Evaluation of Metformin Hydrochloride", "COMPLETED", "PHASE3", "Type 2 Diabetes Mellitus", "Pharmacokinetic and glycemic control study in adult T2DM patients."),
        ("NCT05499812", "Comparative Lipid-Lowering Efficacy of Atorvastatin Calcium Formulations", "RECRUITING", "PHASE3", "Hypercholesterolemia", "Evaluating LDL-C reduction over 24 weeks."),
    ],
    "Sun Pharma": [
        ("NCT05612098", "Atorvastatin Intensive Lipid Management in Cardiovascular Risk Reduction", "RECRUITING", "PHASE3", "Dyslipidemia", "Multi-center Phase 3 study tracking major adverse cardiovascular events."),
        ("NCT05588321", "Metformin Fixed-Dose Combination Safety and Tolerability Study", "COMPLETED", "PHASE3", "Type 2 Diabetes Mellitus", "Long-term HbA1c reduction and GI tolerability assessment."),
    ],
    "AstraZeneca": [
        ("NCT05933410", "Osimertinib (Tagrisso) Maintenance Therapy in EGFR-Mutated NSCLC", "RECRUITING", "PHASE3", "Non-Small Cell Lung Cancer", "Progression-free survival in unresectable Stage III EGFRm NSCLC."),
        ("NCT05877219", "Dapagliflozin (Farxiga) Renal and Cardiovascular Outcomes Trial", "COMPLETED", "PHASE3", "Chronic Kidney Disease", "Evaluating eGFR decline and kidney failure endpoints."),
    ],
}

def seed_sponsor_fallback(sponsor: str, drug_name: str):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    now_utc = datetime.now(timezone.utc).isoformat()
    entries = FALLBACK_TRIALS.get(sponsor, FALLBACK_TRIALS["Regeneron"])
    trials_df = pd.DataFrame([
        {
            "nct_id": nct,
            "sponsor": sponsor,
            "title": title,
            "status": status,
            "phases": phase,
            "conditions": cond,
            "summary": summary,
            "last_updated": "2026-11-15",
            "ingested_at_utc": now_utc,
            "classification": "PUBLIC_REGULATORY"
        }
        for nct, title, status, phase, cond, summary in entries
    ])
    trials_df.to_csv(TRIALS_CSV, index=False)

    fda_df = pd.DataFrame([
        {
            "safety_report_id": "24010001",
            "drug_name": drug_name.upper(),
            "receive_date": "20261110",
            "serious": "Non-Serious",
            "reactions": "Fatigue, Headache, Nausea",
            "outcome": "1",
            "ingested_at_utc": now_utc,
            "classification": "RESTRICTED_PV_DATA"
        }
    ])
    fda_df.to_csv(FDA_CSV, index=False)

def fetch_live_clinical_trials(sponsor: str = "Regeneron", limit: int = 15, replace: bool = True) -> pd.DataFrame:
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
        if not replace and TRIALS_CSV.exists():
            existing = pd.read_csv(TRIALS_CSV, dtype=str)
            combined = pd.concat([existing, new_df], ignore_index=True).drop_duplicates(subset=["nct_id"], keep="last")
        else:
            combined = new_df
        combined.to_csv(TRIALS_CSV, index=False)
    return new_df

def fetch_live_fda_events(drug_name: str = "DUPIXENT", limit: int = 15, replace: bool = True) -> pd.DataFrame:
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
        if not replace and FDA_CSV.exists():
            existing = pd.read_csv(FDA_CSV, dtype=str)
            combined = pd.concat([existing, new_df], ignore_index=True).drop_duplicates(subset=["safety_report_id"], keep="last")
        else:
            combined = new_df
        combined.to_csv(FDA_CSV, index=False)
    return new_df

def load_lakehouse_tables() -> tuple[pd.DataFrame, pd.DataFrame]:
    if not TRIALS_CSV.exists() or not FDA_CSV.exists():
        seed_sponsor_fallback("Regeneron", "DUPIXENT")
    trials = pd.read_csv(TRIALS_CSV, dtype=str).fillna("")
    fda = pd.read_csv(FDA_CSV, dtype=str).fillna("")
    if not trials.empty and "last_updated" in trials.columns:
        trials = trials.sort_values("last_updated", ascending=False)
    if not fda.empty and "receive_date" in fda.columns:
        fda = fda.sort_values("receive_date", ascending=False)
    return trials, fda
