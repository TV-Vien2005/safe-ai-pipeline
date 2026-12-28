"""Step 8: Audit Log & AI Attribution Logger (Owner: Vien).

TODO (Vien - Phase 2):
- Persist every pipeline run to reports/audit_log.jsonl.
- Include tool/model, prompt version, risk level, validation errors, QA decision,
  and full 4-part AI Attribution (tool, purpose, AI-generated scope, human edits/verification).
"""

import json
from pathlib import Path
from src.models import PipelineResult

DEFAULT_AUDIT_PATH = Path("reports/audit_log.jsonl")


def log_audit(result: PipelineResult, audit_path: Path = DEFAULT_AUDIT_PATH) -> Path:
    """Append one pipeline run record as JSONL."""
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    with audit_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(result.to_dict(), ensure_ascii=False, default=str) + "\n")
    return audit_path
