"""End-to-End Safe AI Coding Assistant Pipeline Orchestrator (Owner: Vien).

Control flow:
  Step 1: Input Guard       -> invalid => stop (REJECT)
  Step 2: Classify & Redact -> BLOCKED => stop immediately (REJECT, no LLM call)
  Step 3-4: Prompt Builder  -> load versioned R/C/T + XML template
  Step 5: Model Runner      -> Groq Cloud API (openai/gpt-oss-120b / openai/gpt-oss-20b) or Mock
  Step 6: JSON Validator    -> invalid => bounded retry (<= max_retries), then REJECT
  Step 7: QA/QC Gate        -> Syntax/Logic + Discount Oracle + Accept/Fix/Reject
  Step 8: Audit Logger      -> write trace + 4-part AI Attribution for 100% of runs
"""

from __future__ import annotations

import uuid
from pathlib import Path

from src.audit.audit_logger import DEFAULT_AUDIT_PATH, log_audit
from src.guard.input_guard import check_input
from src.models import (
    AIAttribution,
    Decision,
    ErrorCategory,
    PipelineRequest,
    PipelineResult,
    QAResult,
    RiskLevel,
    utc_now_iso,
)
from src.prompt.prompt_builder import build_prompt, build_retry_prompt
from src.qa.qa_gate import evaluate_qa
from src.redact.redactor import classify_and_redact
from src.runner.model_runner import resolve_fpt_config, run_model
from src.validator.json_validator import validate_output


def run_pipeline(
    request: PipelineRequest,
    audit_path: Path | None = DEFAULT_AUDIT_PATH,
) -> PipelineResult:
    """Execute the full Safe AI Coding Assistant Pipeline."""
    run_id = uuid.uuid4().hex[:10]
    timestamp = utc_now_iso()

    def _finalize(result: PipelineResult) -> PipelineResult:
        if audit_path is not None:
            log_audit(result, audit_path=audit_path)
        return result

    # Step 1: Input Guard
    guard = check_input(request)
    if not guard.is_valid:
        return _finalize(
            PipelineResult(
                run_id=run_id,
                timestamp=timestamp,
                request=request,
                guard=guard,
                qa=QAResult(
                    error_category=ErrorCategory.SYNTAX,
                    decision=Decision.REJECT,
                    reason=guard.error_message,
                    syntax_status="NOT_RUN",
                    logic_status="NOT_RUN",
                ),
                final_decision=Decision.REJECT,
                error_category=ErrorCategory.SYNTAX,
                stopped_at="input_guard",
                attribution=AIAttribution(
                    tool_and_model="None (stopped before LLM)",
                    purpose=f"Coding assistant task: {request.task_type}",
                    ai_generated_scope="None",
                    human_edited_and_verified="Blocked by rule-based Input Guard.",
                ),
            )
        )

    # Step 2: Classify & Redact
    redaction = classify_and_redact(request.raw_input)
    if redaction.risk_level == RiskLevel.BLOCKED:
        return _finalize(
            PipelineResult(
                run_id=run_id,
                timestamp=timestamp,
                request=request,
                guard=guard,
                redaction=redaction,
                qa=QAResult(
                    error_category=ErrorCategory.LOGIC,
                    decision=Decision.REJECT,
                    reason=redaction.blocked_reason,
                    syntax_status="NOT_RUN",
                    logic_status="NOT_RUN",
                ),
                final_decision=Decision.REJECT,
                error_category=ErrorCategory.LOGIC,
                stopped_at="redact_blocked",
                attribution=AIAttribution(
                    tool_and_model="None (BLOCKED before LLM)",
                    purpose=f"Coding assistant task: {request.task_type}",
                    ai_generated_scope="None",
                    human_edited_and_verified=f"Blocked by Security Redactor: {redaction.blocked_reason}",
                ),
            )
        )

    # Step 3-4: Prompt Builder
    prompt_bundle = build_prompt(
        task_type=request.task_type,
        safe_input=redaction.redacted_text,
        template_version=request.template_version,
    )

    # Step 5 & 6: Model Runner + JSON Validation with bounded retries
    retry_count = 0
    current_prompt = prompt_bundle
    model_response = None
    validation = None

    while True:
        model_response = run_model(
            prompt=current_prompt,
            model_name=request.model_name,
            use_mock=request.use_mock,
            task_type=request.task_type,
        )
        validation = validate_output(model_response.raw_text)
        if validation.is_valid:
            break
        if retry_count >= request.max_retries:
            break
        retry_count += 1
        current_prompt = build_retry_prompt(
            original_bundle=prompt_bundle,
            previous_raw_output=model_response.raw_text,
            errors=validation.errors,
        )

    # Step 7: QA/QC Gate
    qa = evaluate_qa(
        validation=validation,
        run_oracle=request.run_discount_oracle,
        retry_count=retry_count,
    )

    stopped_at = "json_validator_exhausted" if not validation.is_valid else "completed"
    if model_response.is_mock:
        tool_label = f"MockRunner ({request.model_name})"
    else:
        _, live_url, live_aliases = resolve_fpt_config()
        provider = "Groq API" if "groq" in live_url.lower() else "FPT AI Factory"
        resolved_model = live_aliases.get(request.model_name, request.model_name)
        tool_label = f"{provider} ({resolved_model})"
    attribution = AIAttribution(
        tool_and_model=tool_label,
        purpose=f"Automated coding assistance ({request.task_type}) via template {prompt_bundle.template_id}",
        ai_generated_scope="Structured JSON analysis, explanation, and code proposal",
        human_edited_and_verified=f"Automated JSON schema validation + QA/QC Gate ({qa.decision.value}); human reviewer verifies final output.",
    )

    return _finalize(
        PipelineResult(
            run_id=run_id,
            timestamp=timestamp,
            request=request,
            guard=guard,
            redaction=redaction,
            prompt=prompt_bundle,
            model_response=model_response,
            validation=validation,
            qa=qa,
            retry_count=retry_count,
            final_decision=qa.decision,
            error_category=qa.error_category,
            stopped_at=stopped_at,
            attribution=attribution,
        )
    )
