import re
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path

AUDIT_LOG_PATH = Path("data/governance_audit.jsonl")
GENESIS_HASH = "0" * 64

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

def _compute_record_hash(payload: dict) -> str:
    hashable = {k: v for k, v in payload.items() if k != "record_hash"}
    canonical = json.dumps(hashable, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

def _get_last_hash() -> str:
    if not AUDIT_LOG_PATH.exists():
        return GENESIS_HASH
    lines = [line.strip() for line in AUDIT_LOG_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines:
        return GENESIS_HASH
    try:
        last_record = json.loads(lines[-1])
        return str(last_record.get("record_hash", GENESIS_HASH))
    except Exception:
        return GENESIS_HASH

def write_audit_log(user_role: str, query: str, route: str, citations: list[str], faithfulness_score: float, pii_flags: list[str]):
    AUDIT_LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    prev_hash = _get_last_hash()
    record = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "user_role": user_role,
        "sanitized_query": query,
        "agent_route": route,
        "citations": citations,
        "grounding_faithfulness": round(faithfulness_score, 3),
        "pii_redacted": pii_flags,
        "prev_hash": prev_hash,
    }
    record["record_hash"] = _compute_record_hash(record)
    with open(AUDIT_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record

def verify_audit_chain() -> dict:
    if not AUDIT_LOG_PATH.exists():
        return {"valid": True, "total_records": 0, "message": "No audit records logged yet."}

    lines = [line.strip() for line in AUDIT_LOG_PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    expected_prev = GENESIS_HASH
    verified_count = 0

    for idx, line in enumerate(lines, start=1):
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            return {
                "valid": False,
                "total_records": len(lines),
                "message": f"Corrupted JSON syntax detected at audit entry #{idx}.",
            }

        # Skip legacy pre-hash entries if any existed before upgrade
        if "record_hash" not in rec:
            continue

        if rec.get("prev_hash") != expected_prev:
            return {
                "valid": False,
                "total_records": len(lines),
                "message": f"Broken hash chain link at entry #{idx}: prev_hash mismatch.",
            }

        recomputed = _compute_record_hash(rec)
        if rec.get("record_hash") != recomputed:
            return {
                "valid": False,
                "total_records": len(lines),
                "message": f"Tampering detected at entry #{idx}: SHA-256 digest mismatch.",
            }

        expected_prev = recomputed
        verified_count += 1

    return {
        "valid": True,
        "total_records": verified_count,
        "head_hash": expected_prev if verified_count > 0 else "",
        "message": f"Cryptographic Integrity Verified: {verified_count} SHA-256 chained entries intact (0 tampering detected).",
    }
