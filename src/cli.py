"""CLI entrypoint for Safe AI Coding Assistant Pipeline (Owner: Vien).

Example usage:
    python -m src.cli --task generate --input "Write calculate_discount function" --model GLM-5.4 --mock --oracle
"""

from __future__ import annotations

import argparse
import json
import sys

from src.models import PipelineRequest
from src.pipeline import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Safe AI Coding Assistant Pipeline CLI")
    parser.add_argument("--task", choices=["debug", "review", "generate"], required=True, help="Coding task type")
    parser.add_argument("--input", dest="raw_input", required=True, help="Developer prompt or code snippet")
    parser.add_argument("--model", default="GLM-5.4", help="LLM model name (GLM-5.4 or Qwen4-35B-A3B)")
    parser.add_argument("--template-version", default="v1", help="Prompt template version")
    parser.add_argument("--mock", action="store_true", help="Run with offline MockModelRunner (no API key needed)")
    parser.add_argument("--oracle", action="store_true", help="Run Discount Business Logic Test Oracle")
    parser.add_argument("--max-retries", type=int, default=2, help="Max JSON retry attempts")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    request = PipelineRequest(
        task_type=args.task,
        raw_input=args.raw_input,
        model_name=args.model,
        template_version=args.template_version,
        use_mock=args.mock,
        run_discount_oracle=args.oracle,
        max_retries=args.max_retries,
    )
    result = run_pipeline(request)
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
