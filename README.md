# 🧬 Pharma Regulated Agentic AI & RAG Copilot
### Governed Clinical Trials & Pharmacovigilance Intelligence Framework

This repository serves as an enterprise-grade, self-contained **Forward Deployment AI Copilot** engineered for regulated pharmaceutical and clinical environments. It connects directly to **live U.S. NIH ClinicalTrials.gov v2** and **openFDA FAERS** endpoints with a resilient **CSV Silver Lakehouse**, enforces **PII/PHI redaction and Role-Based Access Control (RBAC)** policies, routes queries across **Telemetry Aggregations and Hybrid Citation RAG**, and scores every output through an automated **Grounding Faithfulness Gate**.

### About

**Regulated Pharma Agentic AI & RAG Copilot** built with **Streamlit**, **FastAPI**, **TF-IDF Hybrid Retrieval**, and **OpenAI / Local Grounded Synthesis**. Features **live ClinicalTrials.gov & openFDA ingestion**, **automated PII/PHI redaction**, **RBAC masking for restricted pharmacovigilance data**, and **immutable JSONL compliance audit trails**.

### ⭐ Show Your Support

If you like the UI design, governance guardrails, or regulated clinical AI architecture behind **Pharma Regulated Agentic RAG**, please consider giving this repository a **Star ⭐** on GitHub! It helps showcase this work and motivates future builds.

---

## Architecture Overview

### System Data Flow Architecture
The diagram below illustrates how live regulatory APIs and custom CSV datasets flow through governance guardrails, hybrid retrieval, and grounding verification before reaching the end user:

```mermaid
flowchart TD
    subgraph Data_Ingestion_Layer [Data Ingestion & Silver CSV Layer]
        A[live_fetcher.py<br>ClinicalTrials.gov v2 & openFDA APIs] e1@-->|Live JSON / Seed Fallback| B[(Governed CSV Lakehouse<br>silver_clinical_trials & silver_fda_events)]
        U[ui/app.py<br>Custom CSV Uploader] e2@-->|User Datasets| B
    end

    subgraph Governance_Security_Layer [Governance & Guardrail Layer]
        Q[User Query + Active Role] e3@--> C[guardrails.py<br>PII/PHI Regex Redactor]
        C e4@-->|Sanitized Query| D{guardrails.py<br>RBAC Access Policy}
        B e5@-->|Public & Restricted Records| D
    end

    subgraph Agentic_RAG_Engine [Agentic Routing & Grounded Synthesis]
        D e6@-->|Role-Filtered Context| E[copilot_agent.py<br>Supervisor Intent Router]
        E e7@-->|HYBRID_SQL_AND_RAG| F[Telemetry Aggregator<br>Phase / Status / Seriousness Counts]
        E e8@-->|RAG_EVIDENCE_SYNTHESIS| G[retriever.py<br>TF-IDF + Exact ID Boost Retriever]
        F & G e9@--> H[Grounded Synthesizer<br>OpenAI GPT-4o-mini / Local Extractive]
    end

    subgraph Evaluation_Audit_Layer [Evaluation & Compliance Audit Layer]
        H e10@--> I[evaluator.py<br>Citation Precision & Faithfulness Gate]
        I e11@-->|Score >= 0.65 PASS| J[ui/app.py & api/main.py<br>Verified Response + Citations]
        I e12@-->|Write Immutable Record| K[(governance_audit.jsonl<br>Lineage & Compliance Trail)]
    end

    %% Running Flow Animation Definitions
    e1@{ animate: true }
    e2@{ animate: true }
    e3@{ animate: true }
    e4@{ animate: true }
    e5@{ animate: true }
    e6@{ animate: true }
    e7@{ animate: true }
    e8@{ animate: true }
    e9@{ animate: true }
    e10@{ animate: true }
    e11@{ animate: true }
    e12@{ animate: true }

    %% Clean Light-Friendly Subgraph Styling
    style Data_Ingestion_Layer fill:#f4f6f9,stroke:#90a4ae,stroke-width:1.5px,color:#1a1a1a
    style Governance_Security_Layer fill:#fff8e1,stroke:#f9a825,stroke-width:2px,color:#1a1a1a
    style Agentic_RAG_Engine fill:#e3f2fd,stroke:#1976d2,stroke-width:2px,color:#1a1a1a
    style Evaluation_Audit_Layer fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px,color:#1a1a1a
```

### Governance & Grounding Logic Flow
The Copilot enforces deterministic security checks before retrieval and validates every generated claim against source evidence:

```mermaid
flowchart TD
    Start[Incoming Clinical / PV Query] --> PII_Scan{Scan for PII / PHI}
    
    PII_Scan -->|Email / Phone / SSN / MRN Found| Redact[Mask with Redaction Tags & Flag Audit]
    PII_Scan -->|Clean Query| RBAC_Check{Evaluate Active RBAC Role}
    Redact --> RBAC_Check
    
    RBAC_Check -->|Clinical_Scientist / Safety_Officer| Full_Access[Allow PUBLIC_REGULATORY + RESTRICTED_PV_DATA]
    RBAC_Check -->|External_Auditor| Restricted_Access[Mask FAERS PV Data / Allow Public Trials Only]
    
    Full_Access --> Retrieve[Retrieve Relevant Evidence + Telemetry]
    Restricted_Access --> Retrieve
    
    Retrieve --> Grounding_Gate{Evaluate Faithfulness & Citations}
    Grounding_Gate -->|Faithfulness >= 0.65| Pass[Publish Verified Answer & Log PASS]
    Grounding_Gate -->|Faithfulness < 0.65| Warn[Flag Low Grounding Warning & Log WARN]

    %% Clean Light-Friendly Node Styling
    style Start fill:#e3f2fd,stroke:#1976d2,stroke-width:2px,color:#1a1a1a
    style PII_Scan fill:#fff8e1,stroke:#f57c00,stroke-width:1.5px,color:#1a1a1a
    style Redact fill:#ffebee,stroke:#d32f2f,stroke-width:1.5px,color:#1a1a1a
    style RBAC_Check fill:#f3e5f5,stroke:#7b1fa2,stroke-width:1.5px,color:#1a1a1a
    style Pass fill:#e8f5e9,stroke:#2e7d32,stroke-width:2px,color:#1a1a1a
    style Warn fill:#fbe9e7,stroke:#e64a19,stroke-width:1.5px,color:#1a1a1a
```

---

## Repository Tree

```text
pharma-regulated-agentic-rag/
│
├── .github/
│   └── workflows/
│       └── ci_eval.yml                # Automated CI/CD PII, RBAC & grounding gate check
│
├── api/
│   └── main.py                        # FastAPI REST endpoints (/health, /sync, /ask)
│
├── src/
│   ├── __init__.py
│   ├── agents/
│   │   ├── __init__.py
│   │   └── copilot_agent.py           # Supervisor intent router & grounded synthesizer
│   ├── evals/
│   │   ├── __init__.py
│   │   └── evaluator.py               # Inline citation precision & faithfulness scorer
│   ├── governance/
│   │   ├── __init__.py
│   │   └── guardrails.py              # PII/PHI regex redactor, RBAC & JSONL audit logger
│   ├── pipelines/
│   │   ├── __init__.py
│   │   └── live_fetcher.py            # ClinicalTrials.gov v2 + openFDA CSV ingestion
│   └── rag/
│       ├── __init__.py
│       └── retriever.py               # TF-IDF cosine retriever with exact ID boosting
│
├── ui/
│   └── app.py                         # Interactive Streamlit governance & copilot console
│
├── Dockerfile                         # Container image for Streamlit & FastAPI
├── docker-compose.yml                 # Multi-service orchestration sharing ./data volume
├── requirements.txt                   # Python dependencies
└── README.md
```

---

## Core System Architecture Breakdown

### 🤖 Agentic AI Subsystem (`src/agents/`)
* **`copilot_agent.py`:** Routes user questions between `HYBRID_SQL_AND_RAG` (telemetry aggregations + document evidence) and `RAG_EVIDENCE_SYNTHESIS`. Supports zero-temperature `gpt-4o-mini` generation with strict inline `[NCT...]` / `[FAERS-...]` citation enforcement as well as a local extractive fallback mode that runs without an API key.

### 🛡️ Governance & Evaluation Layers (`src/governance/` & `src/evals/`)
* **`guardrails.py`:** Automatically scans and redacts emails, phone numbers, SSNs, and patient Medical Record Numbers (`MRN-...`) prior to retrieval, enforces role-based access control (`Clinical_Scientist`, `Safety_Officer`, `External_Auditor`), and appends every transaction to `data/governance_audit.jsonl`.
* **`evaluator.py`:** Verifies that inline bracket citations map strictly to retrieved context documents and computes a composite **Grounding Faithfulness** score (gate threshold: `>= 0.65`).

### 🌐 Regulatory Ingestion & Hybrid Retrieval (`src/pipelines/` & `src/rag/`)
* **`live_fetcher.py`:** Connects to **NIH ClinicalTrials.gov v2** and **openFDA FAERS** with linked sponsor-to-drug mapping (`Regeneron`, `Pfizer`, `Novartis`, `Roche`, `AstraZeneca`, `Dr. Reddy's`, `Sun Pharma`), resilient cloud fallback datasets, and CSV persistence.
* **`retriever.py`:** Builds a role-filtered TF-IDF index over protocol summaries and pharmacovigilance reports, boosting exact document ID matches while filtering out zero-relevance noise.

### 🖥️ Dual Execution Interfaces (`ui/` & `api/`)
* **`ui/app.py`:** Interactive Streamlit console featuring linked sponsor/drug selectors, custom CSV uploaders, live RBAC role switching, citation inspection, and downloadable CSV audit logs.
* **`api/main.py`:** Production-ready FastAPI microservice exposing `/health`, `/sync`, and `/ask` endpoints for programmatic integration.

---

## Quickstart

### 1. Run Locally with Streamlit
```bash
pip install -r requirements.txt
streamlit run ui/app.py
```

### 2. Run via Docker Compose (UI + FastAPI)
```bash
docker-compose up --build
```
* **Streamlit Console:** `http://localhost:8501`
* **FastAPI Swagger Docs:** `http://localhost:8000/docs`

---

## Disclaimer

This project is a regulated pharmaceutical AI proof-of-concept intended strictly for educational, research, and technical evaluation purposes. While it connects to public NIH ClinicalTrials.gov and openFDA FAERS endpoints, it should not be used for live clinical decision-making, medical diagnosis, or validated GxP regulatory submissions without independent clinical and compliance verification.

Users are responsible for securing their own `OPENAI_API_KEY` locally (such as via `.streamlit/secrets.toml`, environment variables, or the sidebar password input) and adhering to applicable data privacy and API usage policies.

---

## 🛡️ License, Copyright & Compliance Notices

**All Rights Reserved © 2026 T A Srinivas.**

> **Strict Intellectual Property Notice:** This repository is strictly for portfolio viewing and technical evaluation purposes. **DO NOT COPY, CLONE, FORK, OR REDISTRIBUTE** this source code, architecture, or documentation. Stolen copies or unauthorized forks will be reported immediately for a **GitHub DMCA copyright takedown**.

For corporate licensing, enterprise deployment, or commercial inquiries, please contact **`tasrinivass@gmail.com`**.

* **Lead Architect & Developer:** [T A Srinivas (SRINIVASTA)](https://github.com/SRINIVASTA)

### 🌐 Let’s Connect

[![LinkedIn](https://img.shields.io/badge/LinkedIn-0077B5?style=for-the-badge&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/srinivas-t-a-557637119/)
[![Kaggle](https://img.shields.io/badge/Kaggle-20BEFF?style=for-the-badge&logo=kaggle&logoColor=white)](https://www.kaggle.com/srinivasta)
[![Email](https://img.shields.io/badge/Email-D14836?style=for-the-badge&logo=gmail&logoColor=white)](mailto:tasrinivass@gmail.com)
[![GitHub](https://img.shields.io/badge/GitHub-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/srinivasta)
[![Website](https://img.shields.io/badge/Website-000000?style=for-the-badge&logo=website&logoColor=white)](https://srinivasta.github.io)

💡 Engineered with governed Agentic RAG, automated PII/PHI redaction, and RBAC compliance guardrails to bridge live regulatory endpoints with auditable clinical intelligence.
