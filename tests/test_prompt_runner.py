"""Unit & Integration Tests for Prompt Library, PromptBuilder, and ModelRunner (Owner: Dat)."""

from __future__ import annotations

import json
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from src.models import Decision, PipelineRequest, ValidationErrorItem
from src.pipeline import run_pipeline
from src.prompt.prompt_builder import (
    build_naive_before_prompt,
    build_prompt,
    build_retry_prompt,
    list_available_templates,
    load_before_after_cases,
    render_template,
)
from src.runner.benchmark import check_schema_compliance, generate_reports
from src.runner.model_runner import FPTModelRunner, MockModelRunner, SUPPORTED_MODELS, run_model


def test_at_least_three_versioned_templates_exist_with_rct_and_xml() -> None:
    templates = list_available_templates()
    assert len(templates) >= 3
    task_types = {t["task_type"] for t in templates}
    assert {"debug", "review", "generate"}.issubset(task_types)

    for task in ("debug", "review", "generate"):
        bundle = build_prompt(task_type=task, safe_input="def calculate_discount(x): pass", template_version="v1")
        assert "<role>" in bundle.system_prompt
        assert "<output_schema>" in bundle.system_prompt
        assert "<context>" in bundle.user_prompt
        assert "<task>" in bundle.user_prompt
        assert "{{" not in bundle.system_prompt
        assert "{{" not in bundle.user_prompt


def test_render_template_raises_on_missing_variable() -> None:
    with pytest.raises(KeyError):
        render_template("Hello {{missing_var}}", {"other": "value"})


def test_before_after_cases_cover_all_three_tasks() -> None:
    cases = load_before_after_cases()
    assert len(cases) >= 3
    assert {c["task_type"] for c in cases} == {"generate", "debug", "review"}
    for c in cases:
        naive = build_naive_before_prompt(c["task_type"], c["before_prompt"])
        assert naive.template_version == "v0-before"
        assert "<output_schema>" not in naive.system_prompt


def test_build_retry_prompt_embeds_validation_errors() -> None:
    orig = build_prompt("generate", "Write discount function", "v1")
    errors = [
        ValidationErrorItem("missing_field", "severity", "Missing required field 'severity'."),
        ValidationErrorItem("enum", "task_type", "Invalid enum value."),
    ]
    retry_bundle = build_retry_prompt(orig, '{"task_type": "bad"}', errors)
    assert "<retry_feedback>" in retry_bundle.user_prompt
    assert "<validation_errors>" in retry_bundle.user_prompt
    assert "missing_field" in retry_bundle.user_prompt
    assert "severity" in retry_bundle.user_prompt


@pytest.mark.parametrize("model_name", SUPPORTED_MODELS)
@pytest.mark.parametrize("task_type", ["generate", "debug", "review"])
def test_mock_model_runner_produces_schema_compliant_json(model_name: str, task_type: str) -> None:
    bundle = build_prompt(task_type=task_type, safe_input="Calculate order discount", template_version="v1")
    resp = run_model(prompt=bundle, model_name=model_name, use_mock=True, task_type=task_type)
    assert resp.is_mock is True
    assert resp.error == ""
    assert resp.latency_ms > 0
    assert resp.input_tokens > 0
    assert resp.output_tokens > 0

    ok, errors = check_schema_compliance(resp.raw_text)
    assert ok, f"Schema errors for {model_name}/{task_type}: {errors}"


def test_bounded_retry_recovers_once_and_rejects_on_exhaustion() -> None:
    # Case 1: Single failure recovers cleanly on retry=1 -> Decision.FIX
    req_recover = PipelineRequest(
        task_type="generate",
        raw_input="Generate discount logic [SIMULATE_RETRY_ONCE]",
        model_name="openai/gpt-oss-120b",
        use_mock=True,
        max_retries=2,
    )
    res_recover = run_pipeline(req_recover, audit_path=None)
    assert res_recover.retry_count == 1
    assert res_recover.validation is not None and res_recover.validation.is_valid is True
    assert res_recover.final_decision == Decision.FIX

    # Case 2: Persistent broken JSON exhausts max_retries=2 -> Decision.REJECT
    req_reject = PipelineRequest(
        task_type="generate",
        raw_input="Generate discount logic [FORCE_INVALID_JSON]",
        model_name="openai/gpt-oss-20b",
        use_mock=True,
        max_retries=2,
    )
    res_reject = run_pipeline(req_reject, audit_path=None)
    assert res_reject.retry_count == 2
    assert res_reject.validation is not None and res_reject.validation.is_valid is False
    assert res_reject.final_decision == Decision.REJECT
    assert res_reject.stopped_at == "json_validator_exhausted"


def test_fpt_runner_handles_missing_api_key_gracefully() -> None:
    runner = FPTModelRunner(api_key="<YOUR_GROQ_API_KEY>", base_url="https://api.groq.com/openai/v1")
    bundle = build_prompt("generate", "Write discount function", "v1")
    resp = runner.generate(bundle, model_name="openai/gpt-oss-120b")
    assert resp.is_mock is False
    assert resp.raw_text == ""
    assert "FPT_API_KEY" in resp.error


def test_fpt_runner_live_http_roundtrip_against_local_stub() -> None:
    captured: dict = {}

    class StubHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            captured["auth"] = self.headers.get("Authorization")
            captured["path"] = self.path
            captured["body"] = json.loads(self.rfile.read(length).decode("utf-8"))
            payload = {
                "choices": [{"message": {"content": MockModelRunner().generate(
                    build_prompt("generate", "discount", "v1"), "openai/gpt-oss-20b", "generate"
                ).raw_text}}],
                "usage": {"prompt_tokens": 210, "completion_tokens": 145},
            }
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    server = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        runner = FPTModelRunner(api_key="mock-test-token-only", base_url=f"http://127.0.0.1:{port}/v1")
        bundle = build_prompt("generate", "Write calculate_discount", "v1")
        resp = runner.generate(bundle, model_name="openai/gpt-oss-20b")
        assert resp.error == ""
        assert resp.is_mock is False
        assert resp.input_tokens == 210
        assert resp.output_tokens == 145
        assert captured["auth"] == "Bearer mock-test-token-only"
        assert captured["path"] in ("/v1/chat/completions", "/chat/completions")
        assert captured["body"]["model"] == "openai/gpt-oss-20b"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_fpt_runner_retries_on_transient_529() -> None:
    calls = {"count": 0}

    class Flaky529Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:
            return

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            if length:
                self.rfile.read(length)
            calls["count"] += 1
            if calls["count"] == 1:
                err_body = b'{"error": "overloaded"}'
                self.send_response(529)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(err_body)))
                self.end_headers()
                self.wfile.write(err_body)
                return
            payload = {
                "choices": [{"message": {"content": MockModelRunner().generate(
                    build_prompt("generate", "discount", "v1"), "openai/gpt-oss-120b", "generate"
                ).raw_text}}],
                "usage": {"prompt_tokens": 100, "completion_tokens": 90},
            }
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    server = ThreadingHTTPServer(("127.0.0.1", 0), Flaky529Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        runner = FPTModelRunner(
            api_key="mock-test-token-only",
            base_url=f"http://127.0.0.1:{port}",
            http_retries=2,
            backoff_seconds=0.0,
        )
        bundle = build_prompt("generate", "Write calculate_discount", "v1")
        resp = runner.generate(bundle, model_name="openai/gpt-oss-120b")
        assert resp.error == ""
        assert calls["count"] == 2
        assert resp.input_tokens == 100
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_benchmark_generates_both_markdown_reports(tmp_path: Path) -> None:
    model_report, ba_report = generate_reports(use_mock=True, reports_dir=tmp_path)
    assert model_report.exists()
    assert ba_report.exists()
    model_text = model_report.read_text(encoding="utf-8")
    ba_text = ba_report.read_text(encoding="utf-8")
    assert "openai/gpt-oss-120b" in model_text and "openai/gpt-oss-20b" in model_text
    assert "Before" in ba_text and "After" in ba_text
