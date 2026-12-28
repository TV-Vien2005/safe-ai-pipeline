"""CLI entrypoint for Safe AI Coding Assistant Pipeline (Owner: Vien).

Single-run example:
    python -m src.cli --task generate --input "Viết hàm calculate_discount" --model openai/gpt-oss-120b --mock --oracle

Batch redaction evidence example (auto-generates reports/redaction_report.md):
    python -m src.cli --batch-redaction --mock
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from src.audit.audit_logger import DEFAULT_AUDIT_PATH, load_audit_records, summarize_audit
from src.models import PipelineRequest
from src.pipeline import run_pipeline
from src.qa.reporting import generate_evidence_reports
from src.redact.report_generator import DEFAULT_REPORT_PATH, generate_redaction_report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Safe AI Coding Assistant Pipeline CLI")
    parser.add_argument("--task", choices=["debug", "review", "generate"], help="Coding task type")
    parser.add_argument("--input", dest="raw_input", help="Developer prompt or code snippet")
    parser.add_argument("--model", default="openai/gpt-oss-120b", help="LLM model name (openai/gpt-oss-120b or openai/gpt-oss-20b)")
    parser.add_argument("--template-version", default="v1", help="Prompt template version")
    parser.add_argument("--mock", action="store_true", help="Run with offline MockModelRunner (no API key needed)")
    parser.add_argument("--oracle", action="store_true", help="Run Discount Business Logic Test Oracle")
    parser.add_argument("--max-retries", type=int, default=2, help="Max JSON retry attempts")
    parser.add_argument(
        "--batch-redaction",
        action="store_true",
        help="Run all 10 Session 4 samples and auto-generate reports/redaction_report.md",
    )
    parser.add_argument(
        "--audit-path",
        default=str(DEFAULT_AUDIT_PATH),
        help="Path to JSONL audit log file",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    audit_path = Path(args.audit_path)

    if args.batch_redaction:
        report_path, results = generate_redaction_report(
            report_path=DEFAULT_REPORT_PATH,
            audit_path=audit_path,
            model_name=args.model,
            use_mock=args.mock,
        )
        summary = summarize_audit(load_audit_records(audit_path))
        print(
            json.dumps(
                {
                    "report_generated": str(report_path),
                    "samples_processed": len(results),
                    "audit_summary": summary,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0

    if not args.task or not args.raw_input:
        parser.error("--task and --input are required unless --batch-redaction is specified.")

    request = PipelineRequest(
        task_type=args.task,
        raw_input=args.raw_input,
        model_name=args.model,
        template_version=args.template_version,
        use_mock=args.mock,
        run_discount_oracle=args.oracle,
        max_retries=args.max_retries,
    )
    result = run_pipeline(request, audit_path=audit_path)
    generate_evidence_reports()
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())