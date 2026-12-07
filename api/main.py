from fastapi import FastAPI
from pydantic import BaseModel
from src.pipelines.live_fetcher import load_lakehouse_tables, fetch_live_clinical_trials, fetch_live_fda_events
from src.agents.copilot_agent import run_copilot_workflow

app = FastAPI(title="Pharma Regulated Agentic RAG API", version="1.0.0")

class QueryRequest(BaseModel):
    query: str
    user_role: str = "Clinical_Scientist"

@app.get("/health")
def health():
    return {"status": "healthy"}

@app.post("/sync")
def sync_live_data(sponsor: str = "Regeneron", drug: str = "DUPIXENT"):
    t = fetch_live_clinical_trials(sponsor=sponsor, limit=10)
    f = fetch_live_fda_events(drug_name=drug, limit=10)
    return {"trials_synced": len(t), "fda_reports_synced": len(f)}

@app.post("/ask")
def ask_copilot(req: QueryRequest):
    trials_df, fda_df = load_lakehouse_tables()
    return run_copilot_workflow(req.query, req.user_role, trials_df, fda_df)
