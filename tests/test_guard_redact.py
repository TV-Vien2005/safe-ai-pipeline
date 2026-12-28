"""Automated unit & integration tests for Steps 1, 2, and 8 (Owner: Vien)."""

import json
from pathlib import Path

from src.guard.input_guard import check_input
from src.models import Decision, PipelineRequest, RiskLevel
from src.pipeline import run_pipeline
from src.redact.redactor import classify_and_redact
from src.audit.audit_logger import load_audit_records, summarize_audit
from src.redact.report_generator import generate_redaction_report

SAMPLES_PATH = Path("samples/s4_samples.json")


def load_s4_samples() -> list[dict]:
    return json.loads(SAMPLES_PATH.read_text(encoding="utf-8"))


def test_input_guard_valid_tasks():
    for task in ("debug", "review", "generate"):
        res = check_input(PipelineRequest(task_type=task, raw_input="Viết hàm tính chiết khấu"))
        assert res.is_valid is True
        assert res.token_estimate > 0


def test_input_guard_rejects_invalid_cases():
    assert check_input(PipelineRequest(task_type="hack", raw_input="abc")).is_valid is False
    assert check_input(PipelineRequest(task_type="debug", raw_input="   ")).is_valid is False
    assert check_input(PipelineRequest(task_type="debug", raw_input="hi")).is_valid is False
    long_text = "token " * 3000
    res = check_input(PipelineRequest(task_type="review", raw_input=long_text))
    assert res.is_valid is False
    assert "limit" in res.error_message.lower()


def test_all_10_s4_samples_classification_and_redaction():
    samples = load_s4_samples()
    assert len(samples) == 10

    counts = {"SAFE": 0, "REDACTED": 0, "BLOCKED": 0}
    for sample in samples:
        res = classify_and_redact(sample["raw_input"])
        assert res.risk_level.value == sample["expected_risk"], (
            f"{sample['id']} expected {sample['expected_risk']} but got {res.risk_level.value}"
        )
        counts[res.risk_level.value] += 1
        for expected_type in sample["expected_types"]:
            assert expected_type in res.detected_types, (
                f"{sample['id']} missing expected type {expected_type}, got {res.detected_types}"
            )

    assert counts == {"SAFE": 3, "REDACTED": 4, "BLOCKED": 3}

    # Verify sensitive values are completely stripped from redacted output
    m02 = next(s for s in samples if s["id"] == "M02")
    m02_res = classify_and_redact(m02["raw_input"])
    assert "nguyenvana@demo-client.vn" not in m02_res.redacted_text
    assert "<CUSTOMER_EMAIL>" in m02_res.redacted_text

    m03 = next(s for s in samples if s["id"] == "M03")
    m03_res = classify_and_redact(m03["raw_input"])
    assert "10.20.1.15" not in m03_res.redacted_text
    assert "<DB_HOST>" in m03_res.redacted_text


def test_blocked_sample_stops_pipeline_without_llm_call(tmp_path):
    samples = load_s4_samples()
    m01 = next(s for s in samples if s["id"] == "M01")
    audit_file = tmp_path / "audit_log.jsonl"

    result = run_pipeline(
        PipelineRequest(
            task_type=m01["task_type"],
            raw_input=m01["raw_input"],
            use_mock=True,
            sample_id=m01["id"],
        ),
        audit_path=audit_file,
    )

    assert result.redaction is not None
    assert result.redaction.risk_level == RiskLevel.BLOCKED
    assert result.stopped_at == "redact_blocked"
    assert result.model_response is None
    assert result.final_decision == Decision.REJECT
    assert audit_file.exists()
    assert len(audit_file.read_text(encoding="utf-8").strip().splitlines()) == 1


def test_redacted_and_safe_samples_complete_pipeline(tmp_path):
    samples = load_s4_samples()
    audit_file = tmp_path / "audit_log.jsonl"

    for sample_id, expected_risk in (("M02", RiskLevel.REDACTED), ("M07", RiskLevel.SAFE)):
        sample = next(s for s in samples if s["id"] == sample_id)
        result = run_pipeline(
            PipelineRequest(
                task_type=sample["task_type"],
                raw_input=sample["raw_input"],
                use_mock=True,
                sample_id=sample["id"],
            ),
            audit_path=audit_file,
        )
        assert result.redaction is not None
        assert result.redaction.risk_level == expected_risk
        assert result.model_response is not None
        assert result.final_decision == Decision.ACCEPT
def test_batch_redaction_report_auto_generated(tmp_path):
    report_file = tmp_path / "redaction_report.md"
    audit_file = tmp_path / "audit_log.jsonl"

    out_path, results = generate_redaction_report(
        report_path=report_file,
        audit_path=audit_file,
        use_mock=True,
    )

    assert out_path.exists()
    assert len(results) == 10
    content = out_path.read_text(encoding="utf-8")
    for idx in range(1, 11):
        assert f"M{idx:02d}" in content
    assert "3 / 3 (100%)" in content

    records = load_audit_records(audit_file)
    assert len(records) == 10
    summary = summarize_audit(records)
    assert summary["attribution_coverage_pct"] == 100.0
    assert summary["risk_levels"]["BLOCKED"] == 3
    assert summary["decisions"]["REJECT"] == 3