"""Step 6: Structured Output JSON Validator (Owner: An).

TODO (An - Phase 1):
- Load schemas/output_schema.json and validate raw LLM output.
- Explicitly detect and label all 4 required error categories:
  1. syntax        (invalid JSON, markdown fences, extra surrounding text)
  2. missing_field (missing required keys)
  3. enum          (value outside allowed enum list)
  4. length        (string/array violates minLength/maxLength/maxItems)
"""

import json
from src.models import ValidationErrorItem, ValidationResult


def validate_output(raw_text: str) -> ValidationResult:
    """Kickoff stub: basic JSON parse check until An implements full 4-error validator."""
    text = raw_text.strip()
    if not (text.startswith("{") and text.endswith("}")):
        return ValidationResult(
            is_valid=False,
            parsed_json=None,
            errors=[ValidationErrorItem("syntax", "$", "Output is not pure JSON object.")],
        )
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError as exc:
        return ValidationResult(
            is_valid=False,
            parsed_json=None,
            errors=[ValidationErrorItem("syntax", "$", f"JSONDecodeError: {exc}")],
        )
    return ValidationResult(is_valid=True, parsed_json=parsed, errors=[])
