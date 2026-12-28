"""Step 1: Input Guard (Owner: Vien).

Validates task_type (debug/review/generate), input integrity, character limit,
and Vietnamese-aware token estimate before entering Redaction/LLM stages.
"""

from __future__ import annotations

from src.models import GuardResult, PipelineRequest, TaskType

VALID_TASKS = {t.value for t in TaskType}
MIN_INPUT_CHARS = 3
MAX_INPUT_CHARS = 16000
MAX_TOKEN_ESTIMATE = 4000


def estimate_tokens(text: str) -> int:
    """Conservative token estimator for mixed Vietnamese/English/code inputs."""
    if not isinstance(text, str) or not text.strip():
        return 0
    word_based = int(len(text.split()) * 1.8)
    char_based = max(1, len(text) // 3)
    return max(1, word_based, char_based)


def check_input(
    request: PipelineRequest,
    max_tokens: int = MAX_TOKEN_ESTIMATE,
    max_chars: int = MAX_INPUT_CHARS,
) -> GuardResult:
    """Validate incoming request before entering redaction and LLM stages."""
    if not isinstance(request, PipelineRequest):
        return GuardResult(
            is_valid=False,
            token_estimate=0,
            error_message="Request must be a PipelineRequest instance.",
        )

    if not isinstance(request.task_type, str):
        return GuardResult(
            is_valid=False,
            token_estimate=0,
            error_message="task_type must be a string.",
        )

    normalized_task = request.task_type.strip().lower()
    if normalized_task not in VALID_TASKS:
        return GuardResult(
            is_valid=False,
            token_estimate=0,
            error_message=f"Unsupported task_type '{request.task_type}'. Must be one of {sorted(VALID_TASKS)}.",
        )

    if not isinstance(request.raw_input, str) or not request.raw_input.strip():
        return GuardResult(
            is_valid=False,
            token_estimate=0,
            error_message="Input cannot be empty or whitespace only.",
        )

    cleaned = request.raw_input.strip()
    if len(cleaned) < MIN_INPUT_CHARS:
        return GuardResult(
            is_valid=False,
            token_estimate=estimate_tokens(cleaned),
            error_message=f"Input is too short (minimum {MIN_INPUT_CHARS} characters).",
        )

    tokens = estimate_tokens(cleaned)
    if len(cleaned) > max_chars:
        return GuardResult(
            is_valid=False,
            token_estimate=tokens,
            error_message=f"Input exceeds character limit ({len(cleaned)} > {max_chars}).",
        )

    if tokens > max_tokens:
        return GuardResult(
            is_valid=False,
            token_estimate=tokens,
            error_message=f"Input exceeds token limit ({tokens} > {max_tokens}).",
        )

    return GuardResult(is_valid=True, token_estimate=tokens)