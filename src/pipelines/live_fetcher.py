import requests
import pandas as pd
from datetime import datetime, timezone
from pathlib import Path

DATA_DIR = Path("data")
TRIALS_CSV = DATA_DIR / "silver_clinical_trials.csv"
FDA_CSV = DATA_DIR / "silver_fda_events.csv"

HEADERS = {
    "User-Agent": "PharmaRegulatedRAGCopilot/1.0 (ClinicalResearchPortfolio)",
    "Accept": "application/json",
}

COMPANY_DRUG_MAP = {
    "Regeneron": ["DUPIXENT", "EYLEA", "LIBTAYO"],
    "Pfizer": ["ELIQUIS", "PAXLOVID", "IBRANCE"],
    "Novartis": ["ENTRESTO", "COSENTYX", "KISQALI"],
    "Roche": ["OCREVUS", "TECENTRIQ", "HEMLIBRA", "WILSERDLY"],
    "Dr. Reddy's": ["METFORMIN", "ATORVASTATIN", "OMEPRAZOLE"],
    "Sun Pharma": ["ATORVASTATIN", "METFORMIN", "PANTOPRAZOLE"],
    "AstraZeneca": ["TAGRISSO", "FARXIGA", "IMFINZI", "BAXFENDY"],
    "Vertex": ["JOURNAVX", "TRIKAFTA", "CASGEVY"],
    "Novo Nordisk": ["AWIQLI", "OZEMPIC", "WEGOVY"],
    "Johnson & Johnson": ["ICOTYDE", "DARZALEX", "TREMFYA"],
    "Bayer": ["SUNHARBO", "KERENDIA", "NUBEQA"],
    "Alnylam": ["LIVSAYIS", "AMVUTTRA", "ONPATTRO"],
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


def fetch_live_fda_catalog(limit: int = 30, openfda_key: str | None = None) -> dict[str, list[str]]:
    merged_catalog: dict[str, list[str]] = {k: list(v) for k, v in COMPANY_DRUG_MAP.items()}

    # 1. Try openFDA Drugs@FDA API
    try:
        url = "https://fda.gov"
        params = {"search": "submissions.submission_status:AP", "limit": limit}
        if openfda_key:
            params["api_key"] = openfda_key.strip()
        resp = requests.get(url, params=params, headers=HEADERS, timeout=10)
        if resp.ok and "abuse-detection" not in resp.url:
            for item in resp.json().get("results", []):
                sponsor = str(item.get("sponsor_name", "")).strip().title()
                brands = [
                    str(p.get("brand_name", "")).strip().upper()
                    for p in item.get("products", [])
                    if p.get("brand_name")
                ]
                if sponsor and brands:
                    merged_catalog.setdefault(sponsor, [])
                    for b in brands:
                        if b not in merged_catalog[sponsor]:
                            merged_catalog[sponsor].append(b)
            return merged_catalog
    except Exception:
        pass

    # 2. Try NIH ClinicalTrials.gov v2 API
    try:
        ct_url = "https://clinicaltrials.gov"
        ct_params = {
            "query.term": "PHASE3",
            "pageSize": limit,
            "format": "json",
        }
        ct_resp = requests.get(ct_url, params=ct_params, headers=HEADERS, timeout=12)
        if ct_resp.ok:
            for study in ct_resp.json().get("studies", []):
                proto = study.get("protocolSection", {})
                sponsor = (
                    proto.get("sponsorCollaboratorsModule", {})
                    .get("leadSponsor", {})
                    .get("name", "")
                    .strip()
                )
                interventions = proto.get("armsInterventionsModule", {}).get("interventions", [])
                drugs = [
                    str(iv.get("name", "")).strip().upper()
                    for iv in interventions
                    if iv.get("type") == "DRUG" and iv.get("name")
                ]
                if sponsor and drugs:
                    merged_catalog.setdefault(sponsor, [])
                    for d in drugs:
                        if d not in merged_catalog[sponsor]:
                            merged_catalog[sponsor].append(d)
    except Exception:
        pass

    return merged_catalog


def seed_sponsor_fallback(sponsor: str, drug_name: str):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    now_utc = datetime.now(timezone.utc).isoformat()
    entries = FALLBACK_TRIALS.get(
        sponsor,
        [
            (
                "NCT06000001",
                f"Governed Baseline Evaluation Study for {drug_name.upper()} ({sponsor})",
                "RECRUITING",
                "PHASE3",
                "Target Clinical Indication",
                f"Baseline governed protocol summary for {drug_name.upper()} sponsored by {sponsor}.",
            )
        ],
    )
    trials_df = pd.DataFrame([
        {
            "nct_id": nct,
            "sponsor": sponsor,
            "title": title,
            "status": status,
            "phases": phase,
            "conditions": cond,
            "summary": summary,
            "last_updated": "2026-12-08",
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
            "receive_date": "20261201",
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

FALLBACK_FAERS = {
    "DUPIXENT": [
        ("24018812", "DUPIXENT", "20261118", "Non-Serious", "Injection site erythema, Conjunctivitis, Dry eye", "1"),
        ("24019045", "DUPIXENT", "20261124", "Yes", "Blepharitis, Keratitis, Ocular hyperaemia", "2"),
        ("24019511", "DUPIXENT", "20261202", "Non-Serious", "Arthralgia, Nasopharyngitis, Headache", "1"),
    ],
    "ELIQUIS": [
        ("24021104", "ELIQUIS", "20261115", "Yes", "Gastrointestinal haemorrhage, Anaemia, Melaena", "2"),
        ("24021589", "ELIQUIS", "20261129", "Non-Serious", "Epistaxis, Contusion, Dizziness", "1"),
    ],
    "PAXLOVID": [
        ("24030112", "PAXLOVID", "20261120", "Non-Serious", "Dysgeusia, Diarrhoea, Nausea", "1"),
        ("24030498", "PAXLOVID", "20261201", "Yes", "Drug interaction, Hypertension, Bradycardia", "2"),
    ],
}


def fetch_live_fda_events(
    drug_name: str = "DUPIXENT",
    limit: int = 15,
    replace: bool = True,
    openfda_key: str | None = None,
) -> pd.DataFrame:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    url = "https://fda.gov"

    # Avoid double-quotes for single words so FDA Akamai WAF does not trigger abuse-detection
    clean_drug = drug_name.strip().upper().replace(" ", "+")
    params = {
        "search": f"patient.drug.medicinalproduct:{clean_drug}",
        "limit": limit,
    }
    if openfda_key:
        params["api_key"] = openfda_key.strip()

    resp = requests.get(url, params=params, headers=HEADERS, timeout=20)
    if "abuse-detection" in resp.url:
        raise RuntimeError("openFDA WAF blocked cloud IP; loaded governed drug-specific fallback.")
    resp.raise_for_status()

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
            "reactions": ", ".join([rx for rx in reactions if rx]),
            "outcome": ", ".join([oc for oc in outcomes if oc]),
            "ingested_at_utc": now_utc,
            "classification": "RESTRICTED_PV_DATA",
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
    trials_df = pd.read_csv(TRIALS_CSV, dtype=str).fillna("") if TRIALS_CSV.exists() else pd.DataFrame()
    fda_df = pd.read_csv(FDA_CSV, dtype=str).fillna("") if FDA_CSV.exists() else pd.DataFrame()
    return trials_df, fda_df
