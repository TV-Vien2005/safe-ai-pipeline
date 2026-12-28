"""Step 5: Model Runner for FPT AI Factory & Mock Provider (Owner: Dat).

TODO (Dat - Phase 2):
- Implement real API calls via OpenAI-compatible SDK to FPT AI Factory:
  * Model 1: GLM-5.4 (from FPT_MODEL_1 in .env)
  * Model 2: Qwen4-35B-A3B (from FPT_MODEL_2 in .env)
- Measure latency_ms, input_tokens, output_tokens.
- Keep MockModelRunner working offline so automated tests pass without API keys.
"""

import json
from src.models import ModelResponse, PromptBundle


MOCK_DISCOUNT_CODE = (
    "def calculate_discount(order_value, order_date='01/02'):\n"
    "    if isinstance(order_value, bool) or not isinstance(order_value, (int, float)):\n"
    "        raise ValueError('Invalid order_value')\n"
    "    if order_value < 0:\n"
    "        raise ValueError('order_value cannot be negative')\n"
    "    if order_value < 1_000_000:\n"
    "        rate = 0\n"
    "    elif order_value < 5_000_000:\n"
    "        rate = 5\n"
    "    elif order_value < 10_000_000:\n"
    "        rate = 10\n"
    "    else:\n"
    "        rate = 15\n"
    "    holidays = {'01/01', '30/04', '01/05', '02/09'}\n"
    "    if order_value >= 1_000_000 and str(order_date).strip() in holidays:\n"
    "        rate += 5\n"
    "    rate = min(rate, 18)\n"
    "    return int(order_value * rate // 100)\n"
)


def run_model(
    prompt: PromptBundle,
    model_name: str = "GLM-5.4",
    use_mock: bool = False,
    task_type: str = "generate",
) -> ModelResponse:
    """Kickoff stub: returns valid mock JSON so An & Vien can integrate in parallel."""
    mock_payload = {
        "task_type": task_type,
        "summary": f"[MOCK:{model_name}] Completed {task_type} request successfully.",
        "severity": "LOW",
        "code": MOCK_DISCOUNT_CODE,
        "explanation": "Mock response generated for Kickoff contract testing and offline unit tests.",
        "issues_found": [],
    }
    return ModelResponse(
        model_name=model_name,
        raw_text=json.dumps(mock_payload, ensure_ascii=False),
        latency_ms=12.5,
        input_tokens=120,
        output_tokens=180,
        is_mock=True,
    )
