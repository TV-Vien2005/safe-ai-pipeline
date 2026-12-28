"""Step 7b: QA/QC Gate (Owner: An).

TODO (An - Phase 2):
- Classify every run into Syntax / Logic / Both / None.
- Run Discount Test Oracle when run_discount_oracle=True (or discount code detected).
- Decide ACCEPT / FIX / REJECT with clear reason for 100% of runs.
"""

from src.models import Decision, ErrorCategory, QAResult, ValidationResult
from src.qa.discount_oracle import run_discount_oracle


def evaluate_qa(
    validation: ValidationResult,
    run_oracle: bool = False,
    retry_count: int = 0,
) -> QAResult:
    """Kickoff stub: baseline QA decision until An implements full QA/QC Gate."""
    if not validation.is_valid or validation.parsed_json is None:
        return QAResult(
            error_category=ErrorCategory.SYNTAX,
            decision=Decision.REJECT,
            oracle_passed=None,
            reason="Output failed JSON schema validation after bounded retries.",
        )

    oracle_passed = None
    oracle_results = []
    if run_oracle:
        code_str = validation.parsed_json.get("code", "")
        oracle_passed, oracle_results = run_discount_oracle(code_str)
        if not oracle_passed:
            return QAResult(
                error_category=ErrorCategory.LOGIC,
                decision=Decision.FIX,
                oracle_passed=False,
                oracle_results=oracle_results,
                reason="Discount Test Oracle detected business logic failures.",
            )

    decision = Decision.FIX if retry_count > 0 else Decision.ACCEPT
    return QAResult(
        error_category=ErrorCategory.NONE,
        decision=decision,
        oracle_passed=oracle_passed,
        oracle_results=oracle_results,
        reason="Passed JSON validation" + (" and Discount Oracle." if run_oracle else "."),
    )
