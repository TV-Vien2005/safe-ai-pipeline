import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

from src.models import Decision, ErrorCategory
from src.pipeline import run_pipeline
from src.qa.discount_oracle import run_discount_oracle
from src.qa.qa_gate import evaluate_qa
from src.qa.reporting import generate_evidence_reports
from src.redact.redactor import classify_and_redact
from src.runner.model_runner import CANONICAL_DISCOUNT_CODE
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
    passed, results = run_discount_oracle(CANONICAL_DISCOUNT_CODE)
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


def test_discount_oracle_allows_date_slices_and_math_floor():
    code = (
        "import math\n"
        "def calculate_discount(order_value, order_date='01/02'):\n"
        "    if order_value < 0:\n"
        "        raise ValueError('negative')\n"
        "    if order_value < 1_000_000:\n"
        "        rate = 0\n"
        "    elif order_value < 5_000_000:\n"
        "        rate = 5\n"
        "    elif order_value < 10_000_000:\n"
        "        rate = 10\n"
        "    else:\n"
        "        rate = 15\n"
        "    holidays = {'01/01', '30/04', '01/05', '02/09'}\n"
        "    if order_value >= 1_000_000 and order_date[:5] in holidays:\n"
        "        rate += 5\n"
        "    rate = min(rate, 18)\n"
        "    return math.floor(order_value * rate / 100)\n"
    )

    passed, results = run_discount_oracle(code)

    assert passed
    assert all(result.passed for result in results)

    unsafe_code = code.replace("math.floor", "math.sqrt")
    passed, results = run_discount_oracle(unsafe_code)

    assert not passed
    assert results[0].case_name == "candidate rejected"
    assert "math.floor" in results[0].error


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
        validate_output(json.dumps(valid_payload(CANONICAL_DISCOUNT_CODE))),
        run_oracle=True,
    )
    assert accepted.error_category is ErrorCategory.NONE
    assert accepted.syntax_status == "PASS"
    assert accepted.logic_status == "PASS"
    assert accepted.decision is Decision.ACCEPT


def test_redaction_demo_cases_and_blocked_pipeline(tmp_path):
    safe = classify_and_redact("Generate a Python helper function.")
    assert safe.risk_level.value == "SAFE"

    redacted = classify_and_redact("Contact dev@example.com; call 0912345678.")
    assert redacted.risk_level.value == "REDACTED"
    assert "<CUSTOMER_EMAIL>" in redacted.redacted_text
    assert "<PHONE_NUMBER>" in redacted.redacted_text

    blocked_input = 'Please review this code: API_KEY = "sk-demo-9f8e7d6c5b4a3210".'
    blocked = classify_and_redact(blocked_input)
    assert blocked.risk_level.value == "BLOCKED"
    assert "<BLOCKED_API_KEY>" in blocked.redacted_text
    assert "sk-demo-9f8e7d6c5b4a3210" not in blocked.redacted_text

    result = run_pipeline(
        PipelineRequest(
            task_type="generate",
            raw_input=blocked_input,
            use_mock=True,
        ),
        audit_path=tmp_path / "audit.jsonl",
    )
    assert result.stopped_at == "redact_blocked"
    assert result.final_decision is Decision.REJECT
    assert result.qa is not None
    assert result.qa.syntax_status == "NOT_RUN"
    assert result.qa.logic_status == "NOT_RUN"
    assert result.model_response is None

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


def test_pipeline_does_not_generate_evidence_reports(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)

    result = run_pipeline(
        PipelineRequest(task_type="unknown", raw_input="A request."),
        audit_path=None,
    )

    assert result.stopped_at == "input_guard"
    assert not (tmp_path / "reports").exists()


def test_blocked_streamlit_run_shows_stopped_and_refreshes_statistics(monkeypatch):
    core_run_pipeline = run_pipeline
    monkeypatch.setattr(
        "src.pipeline.run_pipeline",
        lambda request: core_run_pipeline(request, audit_path=None),
    )
    monkeypatch.setattr("src.qa.reporting.generate_evidence_reports", lambda: None)

    app = AppTest.from_file(
        Path(__file__).resolve().parents[1] / "app.py",
        default_timeout=10,
    ).run()
    scenario = next(widget for widget in app.selectbox if widget.label == "Demo scenario")
    scenario.select("Blocked").run()
    load_demo = next(button for button in app.button if button.label == "Load demo")
    load_demo.click().run()
    run_pipeline_button = next(
        button for button in app.button if button.label.endswith("Run secure pipeline")
    )
    run_pipeline_button.click().run()

    model_mode = next(metric for metric in app.metric if metric.label == "Model mode")
    activity = next(
        element.value
        for element in app.markdown
        if "pipeline run(s)" in element.value
    )
    assert not app.exception
    assert model_mode.value == "Stopped"
    assert "1 pipeline run(s)" in activity
