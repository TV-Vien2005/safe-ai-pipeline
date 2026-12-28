"""Step 8: Audit Log & AI Attribution Logger (Owner: Vien).

Persists 100% of pipeline runs to reports/audit_log.jsonl with full traceability:
tool/model, prompt version, risk level, error category, decision, and 4-part AI Attribution.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.models import PipelineResult

DEFAULT_AUDIT_PATH = Path("reports/audit_log.jsonl")
REQUIRED_ATTRIBUTION_FIELDS = (
    "tool_and_model",
    "purpose",
    "ai_generated_scope",
    "human_edited_and_verified",
)


def log_audit(result: PipelineResult, audit_path: Path = DEFAULT_AUDIT_PATH) -> Path:
    """Append one pipeline run record as a JSONL line."""
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    with audit_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(result.to_dict(), ensure_ascii=False, default=str) + "\n")
    return audit_path


def load_audit_records(audit_path: Path = DEFAULT_AUDIT_PATH) -> list[dict[str, Any]]:
    """Load all logged pipeline run records from JSONL."""
    if not audit_path.exists():
        return []
    records: list[dict[str, Any]] = []
    for line in audit_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            records.append(json.loads(line))
    return records


def has_complete_attribution(record: dict[str, Any]) -> bool:
    """Verify all 4 mandatory AI Attribution fields are present and non-empty."""
    attr = record.get("attribution")
    if not isinstance(attr, dict):
        return False
    return all(isinstance(attr.get(k), str) and bool(attr[k].strip()) for k in REQUIRED_ATTRIBUTION_FIELDS)


def summarize_audit(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Compute audit statistics across 100% of recorded runs."""
    total = len(records)
    decisions = {"ACCEPT": 0, "FIX": 0, "REJECT": 0}
    error_categories = {"NONE": 0, "SYNTAX": 0, "LOGIC": 0, "BOTH": 0}
    risk_levels = {"SAFE": 0, "REDACTED": 0, "BLOCKED": 0, "N/A": 0}
    complete_attr = 0

    for rec in records:
        dec = str(rec.get("final_decision", "REJECT"))
        decisions[dec] = decisions.get(dec, 0) + 1

        err = str(rec.get("error_category", "NONE"))
        error_categories[err] = error_categories.get(err, 0) + 1

        red = rec.get("redaction") or {}
        risk = str(red.get("risk_level", "N/A")) if isinstance(red, dict) else "N/A"
        risk_levels[risk] = risk_levels.get(risk, 0) + 1

        if has_complete_attribution(rec):
            complete_attr += 1

    coverage = (complete_attr / total * 100.0) if total else 0.0
    return {
        "total_runs": total,
        "decisions": decisions,
        "error_categories": error_categories,
        "risk_levels": risk_levels,
        "complete_attribution_runs": complete_attr,
        "attribution_coverage_pct": round(coverage, 1),
    }