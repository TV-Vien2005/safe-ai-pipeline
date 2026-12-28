"""Generate validator and QA evidence reports from repeatable offline cases."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from src.models import Decision, ValidationResult
from src.qa.qa_gate import evaluate_qa
from src.runner.model_runner import CANONICAL_DISCOUNT_CODE
from src.validator.json_validator import validate_output


def _payload(code: str = "def example():\n    return 1\n") -> dict[str, Any]:
    return {
        "task_type": "generate",
        "summary": "Generate a sample function",
        "severity": "LOW",
        "code": code,
        "explanation": "A concise explanation of this generated function.",
        "issues_found": [],
    }


def _markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines.extend("| " + " | ".join(row) + " |" for row in rows)
    return "\n".join(lines)


def generate_evidence_reports(reports_dir: Path = Path("reports")) -> tuple[Path, Path]:
    """Write JSON validation and QA reports using only offline deterministic inputs."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    generated_at = datetime.now(timezone.utc).isoformat()

    validation_cases = [
        ("valid output", json.dumps(_payload()), "PASS"),
        ("invalid JSON syntax", '{"task_type":', "syntax"),
        ("missing required fields", json.dumps({"task_type": "generate"}), "missing_field"),
        ("invalid enum", json.dumps({**_payload(), "severity": "URGENT"}), "enum"),
        ("invalid length", json.dumps({**_payload(), "summary": "tiny"}), "length"),
    ]
    validation_rows: list[list[str]] = []
    category_counts: dict[str, int] = {}
    for name, raw, expected_category in validation_cases:
        result = validate_output(raw)
        actual_categories = sorted({error.error_type for error in result.errors})
        outcome = "PASS" if (result.is_valid if expected_category == "PASS" else expected_category in actual_categories) else "FAIL"
        category = "valid" if result.is_valid else ", ".join(actual_categories)
        category_counts[category] = category_counts.get(category, 0) + 1
        details = "; ".join(f"{error.field_name}: {error.message}" for error in result.errors) or "No errors"
        validation_rows.append([name, category, outcome, details.replace("|", "\\|")])

    validation_report = "\n".join(
        [
            "# JSON Validation Report",
            "",
            f"Generated: {generated_at}",
            "",
            "The validator checks raw JSON syntax and the Draft 2020-12 schema. Required error classes are syntax, missing_field, enum, and length.",
            "",
            _markdown_table(["Case", "Detected", "Evidence check", "Details"], validation_rows),
            "",
            "## Totals",
            "",
            f"- Cases: {len(validation_cases)}",
            f"- Categories observed: {', '.join(f'{name}={count}' for name, count in sorted(category_counts.items()))}",
            f"- Evidence checks passed: {sum(row[2] == 'PASS' for row in validation_rows)}/{len(validation_rows)}",
            "",
        ]
    )
    validation_path = reports_dir / "json_validation_report.md"
    validation_path.write_text(validation_report, encoding="utf-8")

    qa_cases: list[tuple[str, ValidationResult, bool]] = [
        ("Malformed JSON", validate_output('{"task_type":'), True),
        ("Invalid Python syntax", validate_output(json.dumps(_payload("def broken(:\n    pass"))), True),
        (
            "Discount logic failure",
            validate_output(
                json.dumps(
                    _payload(
                        "def calculate_discount(order_value, order_date='01/02'):\n"
                        "    if order_value < 0:\n"
                        "        raise ValueError('negative')\n"
                        "    return 0\n"
                    )
                )
            ),
            True,
        ),
        ("All discount cases pass", validate_output(json.dumps(_payload(CANONICAL_DISCOUNT_CODE))), True),
        ("Valid non-discount output", validate_output(json.dumps(_payload())), False),
    ]
    qa_rows: list[list[str]] = []
    for name, validation, run_oracle in qa_cases:
        result = evaluate_qa(validation, run_oracle=run_oracle)
        assert result.decision in {Decision.ACCEPT, Decision.FIX, Decision.REJECT}
        qa_rows.append(
            [
                name,
                result.syntax_status,
                result.logic_status,
                result.error_category.value,
                result.decision.value,
                result.reason.replace("|", "\\|"),
            ]
        )

    qa_report = "\n".join(
        [
            "# QA/QC Gate Report",
            "",
            f"Generated: {generated_at}",
            "",
            "Every case records both Syntax and Logic status (Logic is NOT_RUN when no logic oracle applies).",
            "",
            _markdown_table(
                ["Case", "Syntax", "Logic", "Error label", "Decision", "Reason"],
                qa_rows,
            ),
            "",
            "## Demo scenarios",
            "",
            "- **safe**: ordinary coding request (Discount Use Case); the pipeline proceeds without redaction.",
            "- **redacted**: a request containing PII or internal infrastructure (e.g., email, phone, private IP); sensitive tokens are replaced with `<PLACEHOLDER>` before calling the LLM.",
            "- **blocked**: a request containing prohibited secrets/credentials (e.g., API key, password, session token, private key); the pipeline stops immediately before model execution.",
            "",
            f"- Runs in this report: {len(qa_cases)}",
            f"- Decisions: {', '.join(f'{decision.value}={sum(row[4] == decision.value for row in qa_rows)}' for decision in Decision)}",
            "",
        ]
    )
    qa_path = reports_dir / "qa_report.md"
    qa_path.write_text(qa_report, encoding="utf-8")
    return validation_path, qa_path
