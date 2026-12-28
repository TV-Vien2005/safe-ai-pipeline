"""Step 7b: QA/QC Gate (Owner: An).

Classifies syntax and logic outcomes for every run and returns an explicit decision.
"""

import ast

from src.models import Decision, ErrorCategory, QAResult, ValidationResult
from src.qa.discount_oracle import run_discount_oracle


def evaluate_qa(
    validation: ValidationResult,
    run_oracle: bool = False,
    retry_count: int = 0,
) -> QAResult:
    """Apply schema, Python syntax, and optional discount logic checks."""
    if not validation.is_valid or validation.parsed_json is None:
        has_json_syntax_error = any(error.error_type == "syntax" for error in validation.errors)
        return QAResult(
            error_category=ErrorCategory.SYNTAX,
            decision=Decision.REJECT,
            oracle_passed=None,
            syntax_status="FAIL" if has_json_syntax_error else "PASS",
            logic_status="NOT_RUN",
            reason="Output failed JSON schema validation after bounded retries.",
        )

    code_str = validation.parsed_json.get("code", "")
    try:
        ast.parse(code_str)
        syntax_status = "PASS"
    except SyntaxError as exc:
        return QAResult(
            error_category=ErrorCategory.SYNTAX,
            decision=Decision.FIX,
            oracle_passed=None,
            syntax_status="FAIL",
            logic_status="NOT_RUN",
            reason=f"Generated Python has a syntax error at line {exc.lineno}: {exc.msg}",
        )

    oracle_passed = None
    oracle_results = []
    if run_oracle:
        oracle_passed, oracle_results = run_discount_oracle(code_str)
        if not oracle_passed:
            return QAResult(
                error_category=ErrorCategory.LOGIC,
                decision=Decision.FIX,
                oracle_passed=False,
                oracle_results=oracle_results,
                syntax_status=syntax_status,
                logic_status="FAIL",
                reason="Discount Test Oracle detected business logic failures.",
            )

    return QAResult(
        error_category=ErrorCategory.NONE,
        decision=Decision.FIX if retry_count else Decision.ACCEPT,
        oracle_passed=oracle_passed,
        oracle_results=oracle_results,
        syntax_status=syntax_status,
        logic_status="PASS" if run_oracle else "NOT_RUN",
        reason=(
            (
                "Passed JSON schema and Python syntax validation after a retry"
                if retry_count
                else "Passed JSON schema and Python syntax validation"
            )
            + (" and Discount Oracle." if run_oracle else ".")
        ),
    )
