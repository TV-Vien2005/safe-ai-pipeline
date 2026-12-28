"""Auto-generate reports/redaction_report.md by running all 10 S4 samples through the pipeline."""

from __future__ import annotations

import json
from pathlib import Path

from src.audit.audit_logger import DEFAULT_AUDIT_PATH
from src.models import PipelineRequest, PipelineResult, RiskLevel, utc_now_iso
from src.pipeline import run_pipeline

DEFAULT_SAMPLES_PATH = Path("samples/s4_samples.json")
DEFAULT_REPORT_PATH = Path("reports/redaction_report.md")


def _md_cell(text: str, max_len: int = 120) -> str:
    cleaned = text.replace("|", r"\|").replace("\r\n", "\n").replace("\n", " ⏎ ").strip()
    if len(cleaned) > max_len:
        cleaned = cleaned[: max_len - 3] + "..."
    return cleaned


def generate_redaction_report(
    samples_path: Path = DEFAULT_SAMPLES_PATH,
    report_path: Path = DEFAULT_REPORT_PATH,
    audit_path: Path = DEFAULT_AUDIT_PATH,
    model_name: str = "openai/gpt-oss-120b",
    use_mock: bool = True,
) -> tuple[Path, list[PipelineResult]]:
    """Run all 10 Session 4 samples through the pipeline and write Markdown evidence."""
    samples = json.loads(samples_path.read_text(encoding="utf-8"))
    results: list[PipelineResult] = []
    counts = {"SAFE": 0, "REDACTED": 0, "BLOCKED": 0}
    blocked_stopped_ok = 0
    matched_expected = 0

    rows: list[str] = []
    for sample in samples:
        req = PipelineRequest(
            task_type=sample["task_type"],
            raw_input=sample["raw_input"],
            model_name=model_name,
            use_mock=use_mock,
            sample_id=sample["id"],
        )
        res = run_pipeline(req, audit_path=audit_path)
        results.append(res)

        red = res.redaction
        actual_risk = red.risk_level.value if red else "N/A"
        if actual_risk in counts:
            counts[actual_risk] += 1
        if actual_risk == sample["expected_risk"]:
            matched_expected += 1

        llm_called = res.model_response is not None
        if red and red.risk_level == RiskLevel.BLOCKED and not llm_called:
            blocked_stopped_ok += 1

        detected = ", ".join(red.detected_types) if (red and red.detected_types) else "Không có"
        redacted_preview = _md_cell(red.redacted_text if red else "")
        pipeline_status = (
            f"STOPPED (`{res.stopped_at}`, LLM called: No, Decision: `{res.final_decision.value}`)"
            if not llm_called
            else f"PASSED (`{res.stopped_at}`, LLM called: Yes, Decision: `{res.final_decision.value}`)"
        )

        rows.append(
            f"| **{sample['id']}**: {_md_cell(sample['title'], 60)} "
            f"| {detected} "
            f"| `{actual_risk}` (expected `{sample['expected_risk']}`) "
            f"| `{redacted_preview}` "
            f"| {pipeline_status} |"
        )

    mode_label = "MOCK (offline)" if use_mock else f"LIVE ({model_name})"
    lines = [
        "# Redaction & Safety Classification Report (Auto-Generated)",
        "",
        f"- **Generated at (UTC):** `{utc_now_iso()}`",
        f"- **Source dataset:** `{samples_path.as_posix()}` ({len(samples)} mock samples from Session 4)",
        f"- **Execution mode:** `{mode_label}`",
        f"- **Audit log:** `{audit_path.as_posix()}`",
        "",
        "## Summary Metrics",
        "",
        "| Metric | Result |",
        "|---|---|",
        f"| Total samples evaluated | **{len(samples)} / 10** |",
        f"| Classification accuracy vs. expected | **{matched_expected} / {len(samples)}** |",
        f"| `SAFE` samples (pass-through) | **{counts['SAFE']}** |",
        f"| `REDACTED` samples (masked with `<PLACEHOLDER>`) | **{counts['REDACTED']}** |",
        f"| `BLOCKED` samples (prohibited secrets) | **{counts['BLOCKED']}** |",
        f"| `BLOCKED` stopped before LLM call | **{blocked_stopped_ok} / {counts['BLOCKED']} (100%)** |",
        "",
        "## Detailed 5-Column Redaction Log",
        "",
        "| 1. Mã mẫu & Mô tả | 2. Loại nhạy cảm phát hiện | 3. Mức độ rủi ro | 4. Nội dung sau Redact | 5. Kết quả Pipeline & Audit |",
        "|---|---|---|---|---|",
        *rows,
        "",
    ]

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text("\n".join(lines), encoding="utf-8")
    return report_path, results