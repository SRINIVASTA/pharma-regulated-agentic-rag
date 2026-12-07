import requests
import duckdb
import pandas as pd
from datetime import datetime, timezone
from pathlib import Path

DB_PATH = Path("data/governed_lakehouse.duckdb")
HEADERS = {"User-Agent": "PharmaRegulatedAgenticRAG/1.0"}

def init_lakehouse():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH))
    con.execute('''
        CREATE TABLE IF NOT EXISTS silver_clinical_trials (
            nct_id VARCHAR PRIMARY KEY,
            sponsor VARCHAR,
            title VARCHAR,
            status VARCHAR,
            phases VARCHAR,
            conditions VARCHAR,
            summary VARCHAR,
            last_updated VARCHAR,
            ingested_at_utc VARCHAR,
            classification VARCHAR
        )
    ''')
    con.execute('''
        CREATE TABLE IF NOT EXISTS silver_fda_events (
            safety_report_id VARCHAR PRIMARY KEY,
            drug_name VARCHAR,
            receive_date VARCHAR,
            serious VARCHAR,
            reactions VARCHAR,
            outcome VARCHAR,
            ingested_at_utc VARCHAR,
            classification VARCHAR
        )
    ''')
    con.close()

def fetch_live_clinical_trials(sponsor: str = "Regeneron", limit: int = 15) -> pd.DataFrame:
    url = "https://clinicaltrials.gov"
    params = {
        "query.spons": sponsor,
        "pageSize": limit,
        "sort": "LastUpdatePostDate:desc"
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

    df = pd.DataFrame(rows)
    if not df.empty:
        init_lakehouse()
        con = duckdb.connect(str(DB_PATH))
        con.register("df_view", df)
        con.execute("INSERT OR REPLACE INTO silver_clinical_trials SELECT * FROM df_view")
        con.close()
    return df

def fetch_live_fda_events(drug_name: str = "DUPIXENT", limit: int = 15) -> pd.DataFrame:
    url = "https://fda.gov"
    params = {
        "search": f'patient.drug.medicinalproduct:"{drug_name}"',
        "limit": limit
    }
    resp = requests.get(url, params=params, headers=HEADERS, timeout=20)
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
            "reactions": ", ".join(filter(None, reactions)),
            "outcome": ", ".join(filter(None, outcomes)),
            "ingested_at_utc": now_utc,
            "classification": "RESTRICTED_PV_DATA"
        })

    df = pd.DataFrame(rows)
    if not df.empty:
        init_lakehouse()
        con = duckdb.connect(str(DB_PATH))
        con.register("df_fda", df)
        con.execute("INSERT OR REPLACE INTO silver_fda_events SELECT * FROM df_fda")
        con.close()
    return df

def load_lakehouse_tables() -> tuple[pd.DataFrame, pd.DataFrame]:
    init_lakehouse()
    con = duckdb.connect(str(DB_PATH))
    trials = con.execute("SELECT * FROM silver_clinical_trials ORDER BY last_updated DESC").df()
    fda = con.execute("SELECT * FROM silver_fda_events ORDER BY receive_date DESC").df()
    con.close()
    return trials, fda
