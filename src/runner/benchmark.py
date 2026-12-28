"""Automated benchmark generator for Dat's evidence reports:
- reports/model_comparison.md   (openai/gpt-oss-120b vs openai/gpt-oss-20b across generate/debug/review)
- reports/prompt_before_after.md (Unstructured Before prompt vs R/C/T+XML+Schema After prompt)

Usage:
    python -m src.runner.benchmark --mock   # offline reproducible run
    python -m src.runner.benchmark --live   # live Groq API run (requires FPT_API_KEY in .env)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from src.models import PromptBundle, ValidationErrorItem, utc_now_iso
from src.prompt.prompt_builder import (
    SCHEMA_PATH,
    build_naive_before_prompt,
    build_prompt,
    build_retry_prompt,
    load_before_after_cases,
)
from src.runner.model_runner import SUPPORTED_MODELS, resolve_fpt_config, run_model

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
REPORTS_DIR = PROJECT_ROOT / "reports"


def check_schema_compliance(raw_text: str, schema_path: Path = SCHEMA_PATH) -> tuple[bool, list[ValidationErrorItem]]:
    """Pure-Python schema check mirroring schemas/output_schema.json (syntax, missing_field, enum, length)."""
    schema: dict[str, Any] = json.loads(schema_path.read_text(encoding="utf-8"))
    stripped = raw_text.strip()
    if not (stripped.startswith("{") and stripped.endswith("}")):
        return False, [ValidationErrorItem("syntax", "$", "Response is not pure JSON (fences or extra text detected).")]
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError as exc:
        return False, [ValidationErrorItem("syntax", "$", f"Invalid JSON syntax: {exc}")]

    if not isinstance(data, dict):
        return False, [ValidationErrorItem("type", "$", "Top-level JSON must be an object.")]

    errors: list[ValidationErrorItem] = []
    for req in schema.get("required", []):
        if req not in data:
            errors.append(ValidationErrorItem("missing_field", req, f"Missing required field '{req}'."))

    props = schema.get("properties", {})
    if schema.get("additionalProperties") is False:
        for key in data:
            if key not in props:
                errors.append(ValidationErrorItem("syntax", key, f"Unexpected additional field '{key}'."))

    for field_name, rules in props.items():
        if field_name not in data:
            continue
        val = data[field_name]
        if "enum" in rules and val not in rules["enum"]:
            errors.append(
                ValidationErrorItem("enum", field_name, f"Value {val!r} not in allowed enum {rules['enum']}.")
            )
        if rules.get("type") == "string":
            if not isinstance(val, str):
                errors.append(ValidationErrorItem("type", field_name, f"Expected string for '{field_name}'."))
            else:
                if "minLength" in rules and len(val) < rules["minLength"]:
                    errors.append(
                        ValidationErrorItem("length", field_name, f"Length {len(val)} < minLength {rules['minLength']}.")
                    )
                if "maxLength" in rules and len(val) > rules["maxLength"]:
                    errors.append(
                        ValidationErrorItem("length", field_name, f"Length {len(val)} > maxLength {rules['maxLength']}.")
                    )
        if rules.get("type") == "array":
            if not isinstance(val, list):
                errors.append(ValidationErrorItem("type", field_name, f"Expected array for '{field_name}'."))
            elif "maxItems" in rules and len(val) > rules["maxItems"]:
                errors.append(
                    ValidationErrorItem("length", field_name, f"Array len {len(val)} > maxItems {rules['maxItems']}.")
                )

    return len(errors) == 0, errors


def _run_with_bounded_retry(
    bundle: PromptBundle,
    model_name: str,
    task_type: str,
    use_mock: bool,
    max_retries: int = 2,
) -> dict[str, Any]:
    retries = 0
    current = bundle
    total_latency = 0.0
    total_in = 0
    total_out = 0
    last_resp = None
    is_valid = False
    errors: list[ValidationErrorItem] = []

    while True:
        last_resp = run_model(prompt=current, model_name=model_name, use_mock=use_mock, task_type=task_type)
        total_latency += last_resp.latency_ms
        total_in += last_resp.input_tokens
        total_out += last_resp.output_tokens

        if last_resp.error:
            errors = [ValidationErrorItem("api_error", "$", last_resp.error)]
            is_valid = False
            break

        is_valid, errors = check_schema_compliance(last_resp.raw_text)
        if is_valid or retries >= max_retries:
            break
        retries += 1
        current = build_retry_prompt(bundle, last_resp.raw_text, errors)

    return {
        "model_name": model_name,
        "task_type": task_type,
        "template_id": bundle.template_id,
        "json_valid": is_valid,
        "retries": retries,
        "latency_ms": round(total_latency, 2),
        "input_tokens": total_in,
        "output_tokens": total_out,
        "error": last_resp.error if last_resp else "",
        "error_types": [e.error_type for e in errors],
        "raw_preview": (last_resp.raw_text[:160].replace("\n", " ") if last_resp else ""),
    }


def generate_reports(
    use_mock: bool = True,
    reports_dir: Path = REPORTS_DIR,
    models: tuple[str, ...] = SUPPORTED_MODELS,
) -> tuple[Path, Path]:
    """Run comparison benchmarks and generate reports/model_comparison.md & reports/prompt_before_after.md."""
    reports_dir.mkdir(parents=True, exist_ok=True)
    cases = load_before_after_cases()
    timestamp = utc_now_iso()
    _, live_base_url, live_aliases = resolve_fpt_config()
    if use_mock:
        mode_label = "OFFLINE MOCK (`--mock`)"
        display_names = {m: m for m in models}
    else:
        provider = "Groq OpenAI-Compatible API" if "groq" in live_base_url.lower() else "FPT AI Factory"
        mode_label = f"LIVE {provider} (`--live`, endpoint `{live_base_url}`)"
        display_names = {m: live_aliases.get(m, m) for m in models}

    # 1. Model comparison across generate / debug / review using After (v1) templates
    model_rows: list[dict[str, Any]] = []
    for case in cases:
        after_bundle = build_prompt(
            task_type=case["task_type"],
            safe_input=case["input_text"],
            template_version="v1",
        )
        for model_name in models:
            res = _run_with_bounded_retry(
                bundle=after_bundle,
                model_name=model_name,
                task_type=case["task_type"],
                use_mock=use_mock,
            )
            res["case_id"] = case["case_id"]
            res["display_model"] = display_names[model_name]
            model_rows.append(res)
            if not use_mock:
                time.sleep(2.0)

    # Aggregate stats per model
    summary_lines: list[str] = []
    for model_name in models:
        subset = [r for r in model_rows if r["model_name"] == model_name]
        valid_count = sum(1 for r in subset if r["json_valid"])
        avg_lat = round(sum(r["latency_ms"] for r in subset) / max(1, len(subset)), 2)
        tot_tok = sum(r["input_tokens"] + r["output_tokens"] for r in subset)
        avg_retry = round(sum(r["retries"] for r in subset) / max(1, len(subset)), 2)
        pct = round(100.0 * valid_count / max(1, len(subset)), 1)
        summary_lines.append(
            f"| `{display_names[model_name]}` | {valid_count}/{len(subset)} ({pct}%) | {avg_lat} ms | {tot_tok} | {avg_retry} |"
        )

    title_models = " vs ".join(f"`{display_names[m]}`" for m in models)
    model_md = [
        f"# Model Comparison Report ({title_models})",
        "",
        f"- **Generated at (UTC):** `{timestamp}`",
        f"- **Execution mode:** {mode_label}",
        "- **Generated by:** `python -m src.runner.benchmark` (automated pipeline script)",
        "",
        "## 1. Aggregate Benchmark Summary",
        "",
        "| Model | JSON Schema Pass Rate | Avg Latency | Total Tokens | Avg Retries |",
        "| :--- | :---: | :---: | :---: | :---: |",
        *summary_lines,
        "",
        "## 2. Per-Task Details (`generate`, `debug`, `review`)",
        "",
        "| Case | Task | Model | JSON Valid | Retries | Latency (ms) | Tokens (In/Out) | Notes |",
        "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :--- |",
    ]
    for r in model_rows:
        status = "PASS" if r["json_valid"] else f"FAIL ({', '.join(r['error_types'])})"
        note = " ".join((r["error"] or "OK").split())[:140]
        model_md.append(
            f"| {r['case_id']} | `{r['task_type']}` | `{r['display_model']}` | {status} | "
            f"{r['retries']} | {r['latency_ms']} | {r['input_tokens']}/{r['output_tokens']} | {note} |"
        )

    model_report_path = reports_dir / "model_comparison.md"
    model_report_path.write_text("\n".join(model_md) + "\n", encoding="utf-8")

    # 2. Prompt Before vs After comparison (v0 unstructured vs v1 R/C/T + XML + Schema)
    ba_rows: list[dict[str, Any]] = []
    # Prefer openai/gpt-oss-20b (fast 20B model) for Before/After comparison, or fallback cleanly
    primary_model = "openai/gpt-oss-20b" if "openai/gpt-oss-20b" in models else models[0]
    primary_display = display_names[primary_model]
    for case in cases:
        before_bundle = build_naive_before_prompt(case["task_type"], case["before_prompt"])
        after_bundle = build_prompt(case["task_type"], case["input_text"], template_version="v1")

        # Run single-shot (max_retries=0) to expose raw prompt quality difference directly
        before_res = _run_with_bounded_retry(before_bundle, primary_model, case["task_type"], use_mock, max_retries=0)
        if not use_mock:
            time.sleep(2.0)
        after_res = _run_with_bounded_retry(after_bundle, primary_model, case["task_type"], use_mock, max_retries=0)
        if not use_mock:
            time.sleep(2.0)
        ba_rows.append(
            {
                "case_id": case["case_id"],
                "task_type": case["task_type"],
                "title": case["title"],
                "before": before_res,
                "after": after_res,
                "improvements": case["expected_improvements"],
            }
        )

    before_pass = sum(1 for x in ba_rows if x["before"]["json_valid"])
    after_pass = sum(1 for x in ba_rows if x["after"]["json_valid"])

    ba_md = [
        "# Prompt Engineering Before / After Report",
        "",
        f"- **Generated at (UTC):** `{timestamp}`",
        f"- **Benchmark Model:** `{primary_display}` ({mode_label})",
        "- **Comparison:** Unstructured `v0-before` prompt vs Structured `v1` (`R/C/T` + XML tags + embedded JSON Schema)",
        "",
        "## 1. Overall Impact (Single-Shot JSON Validity without Retry)",
        "",
        f"- **Before (`v0-before`):** `{before_pass}/{len(ba_rows)}` valid JSON responses",
        f"- **After (`v1` R/C/T + XML + Schema):** `{after_pass}/{len(ba_rows)}` valid JSON responses",
        "",
        "## 2. Case-by-Case Comparison",
        "",
        "| Case | Task | Before JSON Valid | Before Error Types | After JSON Valid | Key Engineering Improvements |",
        "| :--- | :--- | :---: | :--- | :---: | :--- |",
    ]
    for row in ba_rows:
        b_ok = "PASS" if row["before"]["json_valid"] else "FAIL"
        a_ok = "PASS" if row["after"]["json_valid"] else "FAIL"
        b_err = ", ".join(row["before"]["error_types"]) or "-"
        imps = "; ".join(row["improvements"])
        ba_md.append(f"| {row['case_id']} | `{row['task_type']}` | {b_ok} | `{b_err}` | {a_ok} | {imps} |")

    ba_report_path = reports_dir / "prompt_before_after.md"
    ba_report_path.write_text("\n".join(ba_md) + "\n", encoding="utf-8")

    return model_report_path, ba_report_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Dat's Model Comparison & Prompt Before/After Benchmarks")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--mock", action="store_true", help="Run offline deterministic MockModelRunner")
    mode.add_argument("--live", action="store_true", help="Run against live Groq Cloud API (.env)")
    args = parser.parse_args(argv)

    use_mock = not args.live
    model_path, ba_path = generate_reports(use_mock=use_mock)
    print(f"Generated: {model_path}")
    print(f"Generated: {ba_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
