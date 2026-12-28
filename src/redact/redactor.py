"""Step 2: Classify & Redact (Owner: Vien).

TODO (Vien - Phase 1):
- Implement full classification into SAFE / REDACTED / BLOCKED.
- Replace sensitive entities with consistent <PLACEHOLDER> tokens.
- Ensure BLOCKED inputs stop the pipeline immediately (no LLM call).
- Validate against all 10 mock samples from Session 4 (samples/s4_samples.json).
"""

from src.models import RedactionResult, RiskLevel


def classify_and_redact(raw_input: str) -> RedactionResult:
    """Kickoff stub: returns SAFE pass-through until Vien implements Phase 1."""
    return RedactionResult(
        risk_level=RiskLevel.SAFE,
        redacted_text=raw_input,
        detected_types=[],
        redaction_count=0,
        blocked_reason="",
    )
