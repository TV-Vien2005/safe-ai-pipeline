"""Shared data contracts for the Safe AI Coding Assistant Pipeline.

DO NOT modify field names or signatures without notifying all 3 team members
(Vien, Dat, An), because every pipeline module relies on these contracts.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any


# Shared Discount Use Case function contract (used by Dat's prompts & An's oracle)
DISCOUNT_FUNCTION_NAME = "calculate_discount"
DISCOUNT_SIGNATURE_DOC = (
    "def calculate_discount(order_value: int | float, order_date: str = '01/02') -> int:\n"
    "    '''Return discount amount in VND (rounded down to integer dong).\n"
    "    Rules:\n"
    "    - Negative order_value -> raise ValueError\n"
    "    - 0 <= order_value < 1_000_000 -> 0%\n"
    "    - 1_000_000 <= order_value < 5_000_000 -> 5%\n"
    "    - 5_000_000 <= order_value < 10_000_000 -> 10%\n"
    "    - order_value >= 10_000_000 -> 15%\n"
    "    - Holidays ('01/01', '30/04', '01/05', '02/09'): +5% if order_value >= 1_000_000\n"
    "    - Max total discount cap: 18%\n"
    "    - Round down discount amount to integer dong.\n"
    "    '''"
)


class TaskType(str, Enum):
    DEBUG = "debug"
    REVIEW = "review"
    GENERATE = "generate"


class RiskLevel(str, Enum):
    SAFE = "SAFE"
    REDACTED = "REDACTED"
    BLOCKED = "BLOCKED"


class ErrorCategory(str, Enum):
    NONE = "NONE"
    SYNTAX = "SYNTAX"
    LOGIC = "LOGIC"
    BOTH = "BOTH"


class Decision(str, Enum):
    ACCEPT = "ACCEPT"
    FIX = "FIX"
    REJECT = "REJECT"


@dataclass
class PipelineRequest:
    task_type: str  # "debug" | "review" | "generate"
    raw_input: str
    model_name: str = "GLM-5.4"
    template_version: str = "v1"
    use_mock: bool = False
    run_discount_oracle: bool = False
    max_retries: int = 2
    sample_id: str | None = None


@dataclass
class GuardResult:
    is_valid: bool
    token_estimate: int = 0
    error_message: str = ""


@dataclass
class RedactionResult:
    risk_level: RiskLevel
    redacted_text: str
    detected_types: list[str] = field(default_factory=list)
    redaction_count: int = 0
    blocked_reason: str = ""


@dataclass
class PromptBundle:
    template_id: str
    template_version: str
    system_prompt: str
    user_prompt: str


@dataclass
class ModelResponse:
    model_name: str
    raw_text: str
    latency_ms: float = 0.0
    input_tokens: int = 0
    output_tokens: int = 0
    is_mock: bool = False
    error: str = ""


@dataclass
class ValidationErrorItem:
    error_type: str  # "syntax" | "missing_field" | "enum" | "length" | "type"
    field_name: str
    message: str


@dataclass
class ValidationResult:
    is_valid: bool
    parsed_json: dict[str, Any] | None = None
    errors: list[ValidationErrorItem] = field(default_factory=list)


@dataclass
class OracleCaseResult:
    case_name: str
    order_value: Any
    order_date: str
    expected: Any
    actual: Any
    passed: bool
    error: str = ""


@dataclass
class QAResult:
    error_category: ErrorCategory
    decision: Decision
    oracle_passed: bool | None = None
    oracle_results: list[OracleCaseResult] = field(default_factory=list)
    reason: str = ""
    syntax_status: str = "NOT_RUN"
    logic_status: str = "NOT_RUN"


@dataclass
class AIAttribution:
    tool_and_model: str
    purpose: str
    ai_generated_scope: str
    human_edited_and_verified: str


@dataclass
class PipelineResult:
    run_id: str
    timestamp: str
    request: PipelineRequest
    guard: GuardResult
    redaction: RedactionResult | None = None
    prompt: PromptBundle | None = None
    model_response: ModelResponse | None = None
    validation: ValidationResult | None = None
    qa: QAResult | None = None
    retry_count: int = 0
    final_decision: Decision = Decision.REJECT
    error_category: ErrorCategory = ErrorCategory.NONE
    stopped_at: str = ""
    attribution: AIAttribution | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()
