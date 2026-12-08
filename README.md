# 🧬 Pharma Regulated Agentic AI & RAG Copilot

A regulated pharmaceutical intelligence platform (`http://localhost:8501`) for **Clinical Trial Protocol Analysis** and **Pharmacovigilance (PV) Signal Detection**, powered by live NIH ClinicalTrials.gov v2 + openFDA FAERS ingestion, HIPAA Safe Harbor PII/PHI redaction, RBAC governance, self-correcting hybrid RAG, and a **21 CFR Part 11 SHA-256 hash-chained compliance ledger**.

## About

**Pharma Regulated Agentic AI & RAG Copilot** provides an auditable, GxP-ready intelligence workflow that combines deterministic SQL/telemetry aggregation with grounded Retrieval-Augmented Generation (RAG). It runs both in **Zero-API Local Grounded Mode** and **Groq Cloud LLM Mode** (`openai/gpt-oss-120b`), complete with automated faithfulness gating, electronic reviewer sign-off, custom letterhead PDF reporting, and Gmail SMTP dispatch.

Built and maintained by [@SRINIVASTA](https://github.com/SRINIVASTA), this repository hosts a Streamlit command center (`ui/app.py`), a FastAPI REST microservice (`api/main.py`), a source-balanced hybrid TF-IDF retriever, cryptographic SHA-256 audit lineage, and ReportLab executive PDF generation.

<img src="assets/desktop.png">

## Modules in this repo

| Module | Description |
| :--- | :--- |
| `ui/app.py` | Main Streamlit workspace featuring live sponsor/drug sync, custom CSV upload with automatic PHI scrubbing, RBAC role switching, 21 CFR Part 11 electronic sign-off, interactive telemetry charts, and sidebar PDF/Gmail dispatch. |
| `src/pipelines/live_fetcher.py` | Live ingestion pipeline for **NIH ClinicalTrials.gov v2** and **openFDA FAERS** with sponsor query aliasing (`Janssen`, `Hoffmann-La Roche`), WAF protection, and multi-sponsor governed baseline fallbacks. |
| `src/rag/retriever.py` | Source-balanced hybrid retriever combining word-level TF-IDF, character n-gram TF-IDF (typo & drug-suffix resilience), clinical synonym expansion, and exact `NCT` / `FAERS` ID boosting. |
| `src/agents/copilot_agent.py` | 3-way agentic router (`HYBRID_SQL_AND_RAG`, `PHARMACOVIGILANCE_SIGNAL_ANALYSIS`, `RAG_EVIDENCE_SYNTHESIS`) with Groq LLM integration, ASCII citation normalization, and a self-correcting faithfulness reflection loop. |
| `src/evals/evaluator.py` | Grounding faithfulness gate measuring domain-filtered lexical overlap, citation precision, sentence-level citation coverage, and blocking hallucinated document IDs. |
| `src/governance/guardrails.py` | HIPAA Safe Harbor PII/PHI redactor (queries & uploaded CSVs), RBAC policy enforcement (`Clinical_Scientist`, `Safety_Officer`, `External_Auditor`), and an immutable **SHA-256 hash-chained audit trail** (`prev_hash` → `record_hash`) with electronic sign-off. |
| `src/governance/pharma_pdf_builder.py` | Single-page executive ReportLab PDF generator rendering custom `[header]`/`[footer]` letterheads, governance metadata tables, grounded synthesis, and structured source lineage. |
| `src/governance/email_service.py` | SSL SMTP dispatch service (`https://gmail.com`) with privacy-preserving recipient masking and automated audit trail logging. |

### Architecture & Governance Workflow

```mermaid
flowchart TD
    subgraph Ingestion_Layer["1. Live Regulatory Data & Lakehouse Layer"]
        A["NIH ClinicalTrials.gov v2 API"] e1@-->|"Sponsor Query + Aliases"| C["live_fetcher.py<br>Silver CSV Lakehouse"]
        B["openFDA FAERS Drug Event API"] e2@-->|"Drug Product Query"| C
        U["Custom CSV Uploader"] e3@-->|"sanitize_dataframe_phi()"| C
    end

    subgraph Governance_Input_Layer["2. Privacy & Access Governance Gate"]
        Q["User Query & Active RBAC Role"] e4@-->|"HIPAA Regex Redaction"| D["guardrails.py<br>PII/PHI Scrubber"]
        D e5@-->|"Role Check"| E{"RBAC Policy"}
        E e6@-->|"Clinical_Scientist / Safety_Officer"| F["Full Access: Trials + FAERS"]
        E e7@-->|"External_Auditor"| G["Masked: Trials Only"]
    end

    subgraph Agentic_RAG_Layer["3. Agentic Router & Hybrid RAG Engine"]
        F e8@--> H["copilot_agent.py<br>3-Way Intent Router"]
        G e9@--> H
        H e10@-->|"Word + Char TF-IDF & Synonyms"| I["retriever.py<br>Source-Balanced Evidence"]
        I e11@--> J{"Synthesis Mode"}
        J e12@-->|"Zero-API Fallback"| K["Local Grounded Extractive Summary"]
        J e13@-->|"Groq Cloud API"| L["Groq LLM + Self-Correcting Loop"]
    end

    subgraph Compliance_Export_Layer["4. Faithfulness Gate, 21 CFR Part 11 Ledger & Export"]
        K e14@--> M["evaluator.py<br>Faithfulness & Hallucination Gate"]
        L e15@--> M
        M e16@-->|"SHA-256 Hash Chain"| N["governance_audit.jsonl<br>Immutable Audit & Sign-Off"]
        N e17@--> O["pharma_pdf_builder.py<br>1-Page Custom Letterhead PDF"]
        O e18@--> P["email_service.py<br>Gmail SSL SMTP Dispatch"]
    end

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
    e13@{ animate: true }
    e14@{ animate: true }
    e15@{ animate: true }
    e16@{ animate: true }
    e17@{ animate: true }
    e18@{ animate: true }
```

### Key Capabilities

* **Live + Governed Regulatory Sync:** Fetches live studies from NIH ClinicalTrials.gov v2 and adverse events from openFDA FAERS across 12+ global pharma sponsors (`Alnylam`, `AstraZeneca`, `Bayer`, `Dr. Reddy's`, `Johnson & Johnson`, `Novartis`, `Novo Nordisk`, `Pfizer`, `Regeneron`, `Roche`, `Sun Pharma`, `Vertex`) with instant governed fallback datasets.
* **HIPAA Safe Harbor PHI Scrubbing & RBAC:** Redacts emails, phone numbers, SSNs, patient names, DOBs, and MRNs from both user queries and uploaded custom CSVs, while restricting `External_Auditor` roles from viewing `RESTRICTED_PV_DATA`.
* **Self-Correcting Grounding Gate:** Verifies lexical overlap, citation precision, and sentence-level citation coverage (`PASS` ≥ `0.65`), automatically triggering a repair pass if an LLM emits ungrounded claims or invalid IDs.
* **21 CFR Part 11 Audit Chain & Letterhead PDF Dispatch:** Appends every query, electronic reviewer sign-off, and email dispatch to a tamper-evident SHA-256 hash chain (`prev_hash` → `record_hash`), and exports a 1-page custom letterhead PDF directly via Gmail SMTP.

## Repository Structure

```text
pharma-regulated-agentic-rag/
├── assets/
│   ├── desktop.png                 # Dashboard preview screenshot
│   ├── logo.png                    # Custom letterhead logo
│   └── qr.png                      # Custom letterhead QR code
├── src/
│   ├── agents/
│   │   └── copilot_agent.py        # 3-way intent router, Groq synthesis & self-correction
│   ├── evals/
│   │   └── evaluator.py            # Grounding faithfulness & hallucination gate
│   ├── governance/
│   │   ├── guardrails.py           # HIPAA PHI redaction, RBAC, SHA-256 ledger & sign-off
│   │   ├── letterhead.py           # ReportLab dynamic letterhead & footer components
│   │   ├── pharma_pdf_builder.py   # 1-page executive clinical/PV PDF builder
│   │   └── email_service.py        # SSL SMTP Gmail dispatch service
│   ├── pipelines/
│   │   └── live_fetcher.py         # ClinicalTrials.gov v2 & openFDA FAERS ingestion
│   ├── rag/
│   │   └── retriever.py            # Source-balanced hybrid word/char TF-IDF retriever
│   └── ui_theme.py                 # Custom dark-mode theme & fixed brand footer
├── ui/
│   └── app.py                      # Main Streamlit application
├── api/
│   └── main.py                     # FastAPI REST endpoints
├── requirements.txt                # Python dependencies
└── README.md
```

## Installation & Local Setup

You can clone and run the **Pharma Regulated Agentic AI & RAG Copilot** locally across Windows, macOS, and Linux:

### 1. Clone the repository

```bash
git clone https://github.com
cd pharma-regulated-agentic-rag
```

### 2. Set up Python environment

```bash
# Create virtual environment
python -m venv venv

# Activate on Windows
venv\Scripts\activate

# Activate on macOS / Linux
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 3. Launch the application

```bash
streamlit run ui/app.py
```

Open your browser and navigate to `http://localhost:8501`.

## License

This repository is licensed under the MIT License — Copyright (c) 2026 [SRINIVASTA](https://github.com/SRINIVASTA).

## Disclaimer & Trademark Notice

This software is intended solely for pharmaceutical data engineering, pharmacovigilance research, and GxP compliance workflow demonstrations. It does not constitute clinical, medical, or regulatory advice, and users must independently verify AI-synthesized outputs against authoritative regulatory sources.

All pharmaceutical company names, sponsor names, and drug brand names referenced in this repository are trademarks or registered trademarks of their respective owners. They are used strictly as public search parameters to query open U.S. government regulatory registries (**NIH ClinicalTrials.gov** and **openFDA FAERS**) and do not imply any affiliation, sponsorship, or endorsement.

## ⭐ Support & Contribution

If you clone, test, or build upon this repository, please consider giving it a **Star (⭐)** on GitHub—it helps others discover the project and supports continued development.

* **Found a bug or have an idea?** Open an [Issue](https://github.com).
* **Want to improve the code?** Feel free to **Fork** this repository and submit a Pull Request.
* **Lead Architect & Developer:** [Srinivasta](https://github.com/SRINIVASTA)

### 🌐 Let’s Connect

[![LinkedIn](https://img.shields.io/badge/LinkedIn-0077B5?style=for-the-badge&logo=linkedin&logoColor=white)](https://www.linkedin.com/in/srinivas-t-a-557637119/)
[![Kaggle](https://img.shields.io/badge/Kaggle-20BEFF?style=for-the-badge&logo=kaggle&logoColor=white)](https://www.kaggle.com/srinivasta)
[![Email](https://img.shields.io/badge/Email-D14836?style=for-the-badge&logo=gmail&logoColor=white)](mailto:tasrinivass@gmail.com)
[![GitHub](https://img.shields.io/badge/GitHub-181717?style=for-the-badge&logo=github&logoColor=white)](https://github.com/SRINIVASTA)
[![Website](https://img.shields.io/badge/Website-000000?style=for-the-badge&logo=website&logoColor=white)](https://srinivasta.github.io)

💡 *Engineered with regulated data governance, cryptographic auditability, and grounded agentic reasoning to bridge clinical trial protocols and real-world pharmacovigilance intelligence.*
