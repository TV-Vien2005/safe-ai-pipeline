import json

from src.models import Decision, ErrorCategory
from src.pipeline import run_pipeline
from src.qa.discount_oracle import run_discount_oracle
from src.qa.qa_gate import evaluate_qa
from src.qa.reporting import generate_evidence_reports
from src.redact.redactor import classify_and_redact
from src.runner.model_runner import MOCK_DISCOUNT_CODE
from src.models import PipelineRequest
from src.validator.json_validator import validate_output


def valid_payload(code: str = "def example():\n    return 1\n") -> dict[str, object]:
    return {
        "task_type": "generate",
        "summary": "Generate a sample function",
        "severity": "LOW",
        "code": code,
        "explanation": "A concise explanation of this generated function.",
        "issues_found": [],
    }


def test_validator_reports_all_required_error_categories():
    cases = (
        ('{"incomplete":', "syntax"),
        (json.dumps({"task_type": "generate"}), "missing_field"),
        (json.dumps({**valid_payload(), "severity": "URGENT"}), "enum"),
        (json.dumps({**valid_payload(), "summary": "tiny"}), "length"),
    )
    for raw, expected_category in cases:
        result = validate_output(raw)
        assert not result.is_valid
        assert expected_category in {error.error_type for error in result.errors}
        assert result.errors[0].field_name
        assert result.errors[0].message


def test_validator_accepts_valid_schema_output():
    result = validate_output(json.dumps(valid_payload()))
    assert result.is_valid
    assert result.parsed_json == valid_payload()
    assert result.errors == []


def test_discount_oracle_checks_required_boundaries_and_holidays():
    passed, results = run_discount_oracle(MOCK_DISCOUNT_CODE)
    assert passed
    assert len(results) >= 15
    assert all(result.passed for result in results)
    assert {result.order_date for result in results}.issuperset(
        {"01/01", "30/04", "01/05", "02/09"}
    )


def test_discount_oracle_rejects_unsafe_candidate_without_running_it():
    code = "import os\ndef calculate_discount(order_value, order_date='01/02'):\n    return 0\n"
    passed, results = run_discount_oracle(code)
    assert not passed
    assert results[0].case_name == "candidate rejected"
    assert "Import" in results[0].error


def test_qa_gate_labels_syntax_logic_and_decisions():
    invalid_json = evaluate_qa(validate_output('{"invalid":'), run_oracle=True)
    assert invalid_json.error_category is ErrorCategory.SYNTAX
    assert invalid_json.syntax_status == "FAIL"
    assert invalid_json.logic_status == "NOT_RUN"
    assert invalid_json.decision is Decision.REJECT

    invalid_python = evaluate_qa(
        validate_output(json.dumps(valid_payload("def broken(:\n    pass"))),
        run_oracle=True,
    )
    assert invalid_python.error_category is ErrorCategory.SYNTAX
    assert invalid_python.syntax_status == "FAIL"
    assert invalid_python.decision is Decision.FIX

    broken_logic_code = (
        "def calculate_discount(order_value, order_date='01/02'):\n"
        "    if order_value < 0:\n"
        "        raise ValueError('negative')\n"
        "    return 0\n"
    )
    broken_logic = evaluate_qa(
        validate_output(json.dumps(valid_payload(broken_logic_code))),
        run_oracle=True,
    )
    assert broken_logic.error_category is ErrorCategory.LOGIC
    assert broken_logic.syntax_status == "PASS"
    assert broken_logic.logic_status == "FAIL"
    assert broken_logic.decision is Decision.FIX

    accepted = evaluate_qa(
        validate_output(json.dumps(valid_payload(MOCK_DISCOUNT_CODE))),
        run_oracle=True,
    )
    assert accepted.error_category is ErrorCategory.NONE
    assert accepted.syntax_status == "PASS"
    assert accepted.logic_status == "PASS"
    assert accepted.decision is Decision.ACCEPT


def test_redaction_demo_cases_and_blocked_pipeline(tmp_path):
    safe = classify_and_redact("Generate a Python helper function.")
    assert safe.risk_level.value == "SAFE"

    redacted = classify_and_redact("Contact dev@example.com; API_KEY=demo-token-123456.")
    assert redacted.risk_level.value == "REDACTED"
    assert "dev@example.com" not in redacted.redacted_text
    assert "demo-token-123456" not in redacted.redacted_text

    blocked = classify_and_redact("CONFIDENTIAL: summarize the production customer database dump.")
    assert blocked.risk_level.value == "BLOCKED"
    assert not blocked.redacted_text

    result = run_pipeline(
        PipelineRequest(
            task_type="generate",
            raw_input="CONFIDENTIAL: summarize the production customer database dump.",
            use_mock=True,
        ),
        audit_path=tmp_path / "audit.jsonl",
    )
    assert result.stopped_at == "redact_blocked"
    assert result.final_decision is Decision.REJECT
    assert result.qa is not None
    assert result.qa.syntax_status == "NOT_RUN"
    assert result.qa.logic_status == "NOT_RUN"

    guard_result = run_pipeline(
        PipelineRequest(task_type="unknown", raw_input="A request."),
        audit_path=tmp_path / "guard-audit.jsonl",
    )
    assert guard_result.qa is not None
    assert guard_result.qa.syntax_status == "NOT_RUN"
    assert guard_result.qa.logic_status == "NOT_RUN"


def test_reports_are_generated(tmp_path):
    validator_report, qa_report = generate_evidence_reports(tmp_path)
    assert validator_report.exists()
    assert qa_report.exists()
    assert "missing_field" in validator_report.read_text(encoding="utf-8")
    assert "Syntax" in qa_report.read_text(encoding="utf-8")
