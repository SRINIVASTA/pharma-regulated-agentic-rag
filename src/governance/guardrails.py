import re
import json
from datetime import datetime, timezone
from pathlib import Path

AUDIT_LOG_PATH = Path("data/governance_audit.jsonl")

PII_PATTERNS = {
    "EMAIL": r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b",
    "PHONE": r"\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}\b",
    "SSN_OR_ID": r"\b\d{3}-\d{2}-\d{4}\b",
    "PATIENT_MRN": r"\bMRN[-:\s]?\d{5,10}\b",
}

def redact_pii_phi(text: str) -> tuple[str, list[str]]:
    redacted_text = text
    detected = []
    for label, pattern in PII_PATTERNS.items():
        if re.search(pattern, redacted_text, flags=re.IGNORECASE):
            detected.append(label)
            redacted_text = re.sub(pattern, f"[REDACTED_{label}]", redacted_text, flags=re.IGNORECASE)
    return redacted_text, detected

def check_rbac_access(role: str, classification: str) -> bool:
    permissions = {
        "Clinical_Scientist": ["PUBLIC_REGULATORY", "RESTRICTED_PV_DATA"],
        "Safety_Officer": ["PUBLIC_REGULATORY", "RESTRICTED_PV_DATA"],
        "External_Auditor": ["PUBLIC_REGULATORY"],
    }
    return classification in permissions.get(role, ["PUBLIC_REGULATORY"])

def write_audit_log(user_role: str, query: str, route: str, citations: list[str], faithfulness_score: float, pii_flags: list[str]):
    AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "user_role": user_role,
        "sanitized_query": query,
        "agent_route": route,
        "citations": citations,
        "grounding_faithfulness": round(faithfulness_score, 3),
        "pii_redacted": pii_flags,
    }
    with open(AUDIT_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    return record
