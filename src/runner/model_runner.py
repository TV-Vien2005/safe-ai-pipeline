"""Step 5: Model Runner for Groq Cloud (openai/gpt-oss-120b & openai/gpt-oss-20b) + Mock (Owner: Dat).

Supports:
- Live execution against Groq OpenAI-compatible endpoint (via `openai` SDK when installed,
  or `httpx` / `urllib` fallback using identical /chat/completions request & response contract).
- Offline deterministic MockModelRunner (`use_mock=True`) covering debug / review / generate tasks,
  before/after prompt sensitivity, and bounded JSON-retry recovery for automated tests.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

from dotenv import load_dotenv

from src.models import ModelResponse, PromptBundle

try:
    from openai import OpenAI  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover - fallback active on environments without openai wheel
    OpenAI = None  # type: ignore[assignment]

try:
    import httpx  # type: ignore[import-not-found]
except ImportError:  # pragma: no cover
    httpx = None  # type: ignore[assignment]

DEFAULT_FPT_BASE_URL = "https://api.groq.com/openai/v1"
SUPPORTED_MODELS = ("openai/gpt-oss-120b", "openai/gpt-oss-20b")

CANONICAL_DISCOUNT_CODE = (
    "def calculate_discount(order_value, order_date='01/02'):\n"
    "    if isinstance(order_value, bool) or not isinstance(order_value, (int, float)):\n"
    "        raise ValueError('order_value must be a number')\n"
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
    "    date_key = str(order_date).strip()[:5]\n"
    "    if order_value >= 1_000_000 and date_key in holidays:\n"
    "        rate += 5\n"
    "    rate = min(rate, 18)\n"
    "    return int((order_value * rate) // 100)\n"
)

IMPERFECT_DISCOUNT_CODE = (
    "def calculate_discount(order_value, order_date='01/02'):\n"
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
    "    if order_value >= 1_000_000 and str(order_date).strip()[:5] in {'01/01', '30/04', '01/05', '02/09'}:\n"
    "        rate += 5\n"
    "    # Missing 18% cap -> triggers QA Gate FIX when tested with >= 10M on holiday\n"
    "    return int((order_value * rate) // 100)\n"
)


def _estimate_token_count(text: str) -> int:
    return max(1, int(len(text.split()) * 1.3)) if text.strip() else 0


def resolve_fpt_config() -> tuple[str, str, dict[str, str]]:
    """Load Groq / OpenAI-compatible API key, base URL, and configured model aliases from .env/environment."""
    load_dotenv(override=False)
    api_key = (os.getenv("FPT_API_KEY") or os.getenv("GROQ_API_KEY") or "").strip()
    base_url = (os.getenv("FPT_BASE_URL") or DEFAULT_FPT_BASE_URL).strip().rstrip("/")
    model_aliases = {
        "openai/gpt-oss-120b": (os.getenv("FPT_MODEL_1") or "openai/gpt-oss-120b").strip(),
        "openai/gpt-oss-20b": (os.getenv("FPT_MODEL_2") or "openai/gpt-oss-20b").strip(),
    }
    return api_key, base_url, model_aliases


def _is_placeholder_key(api_key: str) -> bool:
    if not api_key:
        return True
    lowered = api_key.lower()
    return "your_" in lowered or "<your" in lowered or lowered == "changeme"


class MockModelRunner:
    """Deterministic offline simulator for openai/gpt-oss-120b & openai/gpt-oss-20b."""

    def generate(
        self,
        prompt: PromptBundle,
        model_name: str = "openai/gpt-oss-120b",
        task_type: str = "generate",
    ) -> ModelResponse:
        start = time.perf_counter()
        is_retry = "<retry_feedback>" in prompt.user_prompt or "<validation_errors>" in prompt.user_prompt
        is_before_prompt = prompt.template_version == "v0-before"

        input_tokens = _estimate_token_count(prompt.system_prompt + "\n" + prompt.user_prompt)

        # Deterministic failure triggers for automated testing of Step 6 bounded retry -> Reject
        if "[FORCE_INVALID_JSON]" in prompt.user_prompt:
            raw_text = '{"task_type": "generate", "summary": "broken json...'
            latency = 8.0 if "GLM" in model_name else 6.5
            return ModelResponse(
                model_name=model_name,
                raw_text=raw_text,
                latency_ms=latency,
                input_tokens=input_tokens,
                output_tokens=_estimate_token_count(raw_text),
                is_mock=True,
            )

        if "[SIMULATE_RETRY_ONCE]" in prompt.user_prompt and not is_retry:
            raw_text = '```json\n{"task_type": "generate", "summary": "Short"}\n```'
            return ModelResponse(
                model_name=model_name,
                raw_text=raw_text,
                latency_ms=11.0,
                input_tokens=input_tokens,
                output_tokens=_estimate_token_count(raw_text),
                is_mock=True,
            )

        # Simulate realistic Before (unstructured) vs After (R/C/T + XML + Schema) behavior
        if is_before_prompt:
            if "120b" in model_name:
                raw_text = (
                    "Here is the Python function you requested:\n"
                    "```python\n"
                    f"{IMPERFECT_DISCOUNT_CODE}"
                    "```"
                )
                latency = 18.4
            else:
                raw_text = json.dumps(
                    {
                        "task_type": task_type,
                        "summary": "Ok",  # too short -> violates minLength=5
                        "severity": "INFO",  # invalid enum -> triggers retry
                        "code": IMPERFECT_DISCOUNT_CODE,
                    },
                    ensure_ascii=False,
                )
                latency = 15.2
            return ModelResponse(
                model_name=model_name,
                raw_text=raw_text,
                latency_ms=latency,
                input_tokens=input_tokens,
                output_tokens=_estimate_token_count(raw_text),
                is_mock=True,
            )

        issues_by_task = {
            "generate": [],
            "debug": [
                "Missing ValueError validation for negative order_value.",
                "Holiday +5% bonus was applied even when order_value < 1,000,000.",
                "Missing min(rate, 18) cap and integer floor rounding to VND.",
            ],
            "review": [
                "Negative order_value returned 0 instead of raising ValueError.",
                "Missing 5M and 10M discount tiers plus holiday and 18% cap logic.",
            ],
        }
        severity_by_task = {"generate": "LOW", "debug": "HIGH", "review": "HIGH"}

        # Differentiate mock latency/tokens/subtle quality between 120b and 20b models
        if "20b" in model_name or "Qwen" in model_name:
            latency = 14.8
            code_to_return = CANONICAL_DISCOUNT_CODE
            summary = f"[MOCK:{model_name}] Completed {task_type} task with full Discount rule coverage."
        else:
            latency = 19.6
            code_to_return = CANONICAL_DISCOUNT_CODE
            summary = f"[MOCK:{model_name}] Structured {task_type} output matching schema and oracle."

        payload = {
            "task_type": task_type,
            "summary": summary[:200],
            "severity": severity_by_task.get(task_type, "LOW"),
            "code": code_to_return,
            "explanation": (
                f"Executed {task_type} via template {prompt.template_id} ({prompt.template_version}). "
                "Handles negative errors, 0/5/10/15% tiers, holiday +5% for >=1M, 18% cap, and floor rounding."
            ),
            "issues_found": issues_by_task.get(task_type, []),
        }
        raw_text = json.dumps(payload, ensure_ascii=False)
        elapsed = (time.perf_counter() - start) * 1000.0
        return ModelResponse(
            model_name=model_name,
            raw_text=raw_text,
            latency_ms=round(latency + elapsed, 2),
            input_tokens=input_tokens,
            output_tokens=_estimate_token_count(raw_text),
            is_mock=True,
        )


def _call_via_openai_sdk(
    api_key: str,
    base_url: str,
    model_id: str,
    prompt: PromptBundle,
    timeout: float,
) -> tuple[str, int, int]:
    client = OpenAI(api_key=api_key, base_url=base_url, timeout=timeout)
    completion = client.chat.completions.create(
        model=model_id,
        messages=[
            {"role": "system", "content": prompt.system_prompt},
            {"role": "user", "content": prompt.user_prompt},
        ],
        temperature=0.1,
    )
    content = (completion.choices[0].message.content or "").strip()
    usage = getattr(completion, "usage", None)
    in_tok = int(getattr(usage, "prompt_tokens", 0) or 0)
    out_tok = int(getattr(usage, "completion_tokens", 0) or 0)
    return content, in_tok, out_tok


def _post_chat_completions(
    endpoint: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout: float,
) -> dict[str, Any]:
    if httpx is not None:
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(endpoint, headers=headers, json=payload)
            resp.raise_for_status()
            return resp.json()
    req = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _call_via_http(
    api_key: str,
    base_url: str,
    model_id: str,
    prompt: PromptBundle,
    timeout: float,
) -> tuple[str, int, int]:
    cleaned_base = base_url.rstrip("/")
    candidates = [f"{cleaned_base}/chat/completions"]
    if not cleaned_base.endswith("/v1"):
        candidates.append(f"{cleaned_base}/v1/chat/completions")

    payload = {
        "model": model_id,
        "messages": [
            {"role": "system", "content": prompt.system_prompt},
            {"role": "user", "content": prompt.user_prompt},
        ],
        "temperature": 0.1,
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    data: dict[str, Any] = {}
    last_exc: Exception | None = None
    for idx, endpoint in enumerate(candidates):
        try:
            data = _post_chat_completions(endpoint, headers, payload, timeout)
            last_exc = None
            break
        except Exception as exc:
            last_exc = exc
            is_404 = ("404" in str(exc)) or (
                isinstance(exc, urllib.error.HTTPError) and exc.code == 404
            )
            if is_404 and idx + 1 < len(candidates):
                continue
            raise
    if last_exc is not None:
        raise last_exc

    choices = data.get("choices") or []
    content = ""
    if choices:
        content = ((choices[0].get("message") or {}).get("content") or "").strip()
    usage = data.get("usage") or {}
    in_tok = int(usage.get("prompt_tokens") or 0)
    out_tok = int(usage.get("completion_tokens") or 0)
    return content, in_tok, out_tok


class FPTModelRunner:
    """Live runner calling Groq / OpenAI-compatible serverless inference (openai/gpt-oss-120b & openai/gpt-oss-20b)."""

    TRANSIENT_HTTP_CODES = ("429", "500", "502", "503", "504", "529")

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        timeout: float = 120.0,
        http_retries: int = 3,
        backoff_seconds: float = 3.0,
    ) -> None:
        env_key, env_url, env_aliases = resolve_fpt_config()
        self.api_key = env_key if api_key is None else api_key
        self.base_url = (env_url if base_url is None else base_url).rstrip("/")
        self.model_aliases = {} if base_url is not None else env_aliases
        self.timeout = timeout
        self.http_retries = http_retries
        self.backoff_seconds = backoff_seconds

    def _is_transient_error(self, exc: Exception) -> bool:
        if isinstance(exc, urllib.error.HTTPError) and str(exc.code) in self.TRANSIENT_HTTP_CODES:
            return True
        msg = str(exc)
        return any(f"'{code}" in msg or f" {code} " in msg for code in self.TRANSIENT_HTTP_CODES)

    def generate(self, prompt: PromptBundle, model_name: str = "openai/gpt-oss-120b") -> ModelResponse:
        if _is_placeholder_key(self.api_key):
            return ModelResponse(
                model_name=model_name,
                raw_text="",
                latency_ms=0.0,
                is_mock=False,
                error="Missing valid FPT_API_KEY in .env (or pass --mock for offline testing).",
            )

        resolved_model = self.model_aliases.get(model_name, model_name)
        start = time.perf_counter()
        last_exc: Exception | None = None

        for attempt in range(self.http_retries + 1):
            try:
                if OpenAI is not None:
                    raw_text, in_tok, out_tok = _call_via_openai_sdk(
                        api_key=self.api_key,
                        base_url=self.base_url,
                        model_id=resolved_model,
                        prompt=prompt,
                        timeout=self.timeout,
                    )
                else:
                    raw_text, in_tok, out_tok = _call_via_http(
                        api_key=self.api_key,
                        base_url=self.base_url,
                        model_id=resolved_model,
                        prompt=prompt,
                        timeout=self.timeout,
                    )
                latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
                if in_tok == 0:
                    in_tok = _estimate_token_count(prompt.system_prompt + "\n" + prompt.user_prompt)
                if out_tok == 0 and raw_text:
                    out_tok = _estimate_token_count(raw_text)
                return ModelResponse(
                    model_name=model_name,
                    raw_text=raw_text,
                    latency_ms=latency_ms,
                    input_tokens=in_tok,
                    output_tokens=out_tok,
                    is_mock=False,
                )
            except (urllib.error.HTTPError, urllib.error.URLError, Exception) as exc:
                last_exc = exc
                if attempt < self.http_retries and self._is_transient_error(exc):
                    time.sleep(self.backoff_seconds * (attempt + 1))
                    continue
                break

        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        clean_err = " ".join(str(last_exc).split())
        return ModelResponse(
            model_name=model_name,
            raw_text="",
            latency_ms=latency_ms,
            is_mock=False,
            error=f"{type(last_exc).__name__}: {clean_err}",
        )


def run_model(
    prompt: PromptBundle,
    model_name: str = "openai/gpt-oss-120b",
    use_mock: bool = False,
    task_type: str = "generate",
) -> ModelResponse:
    """Pipeline-facing entrypoint called by src/pipeline.py."""
    if use_mock:
        return MockModelRunner().generate(prompt=prompt, model_name=model_name, task_type=task_type)
    return FPTModelRunner().generate(prompt=prompt, model_name=model_name)
