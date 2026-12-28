"""Step 1: Input Guard (Owner: Vien).

Validates task_type (debug/review/generate), non-empty input, and token/context limits.
"""

from src.models import GuardResult, PipelineRequest, TaskType

VALID_TASKS = {t.value for t in TaskType}
MAX_TOKEN_ESTIMATE = 4000


def estimate_tokens(text: str) -> int:
    """Rough token estimator (Vietnamese-aware conservative heuristic)."""
    if not text:
        return 0
    return max(1, int(len(text.split()) * 1.8))


def check_input(request: PipelineRequest, max_tokens: int = MAX_TOKEN_ESTIMATE) -> GuardResult:
    """Validate incoming request before entering redaction/LLM stages."""
    if request.task_type not in VALID_TASKS:
        return GuardResult(
            is_valid=False,
            token_estimate=0,
            error_message=f"Unsupported task_type '{request.task_type}'. Must be one of {sorted(VALID_TASKS)}.",
        )
    if not isinstance(request.raw_input, str) or not request.raw_input.strip():
        return GuardResult(
            is_valid=False,
            token_estimate=0,
            error_message="Input cannot be empty.",
        )
    tokens = estimate_tokens(request.raw_input)
    if tokens > max_tokens:
        return GuardResult(
            is_valid=False,
            token_estimate=tokens,
            error_message=f"Input exceeds token limit ({tokens} > {max_tokens}).",
        )
    return GuardResult(is_valid=True, token_estimate=tokens)
