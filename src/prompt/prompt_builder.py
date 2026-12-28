"""Step 3 & 4: Prompt Builder & Versioned Prompt Library (Owner: Dat).

Implements:
- Loading >= 3 versioned JSON prompt templates (debug, review, generate) from prompts/
- Rendering {{...}} variables using Role / Context / Task (R/C/T) + XML tags + embedded JSON schema
- Building naive "before" prompts for Before/After evaluation
- Building bounded-retry prompts with detailed JSON validation errors from Step 6
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from src.models import (
    DISCOUNT_SIGNATURE_DOC,
    PromptBundle,
    ValidationErrorItem,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
PROMPTS_DIR = PROJECT_ROOT / "prompts"
SCHEMA_PATH = PROJECT_ROOT / "schemas" / "output_schema.json"

_PLACEHOLDER_PATTERN = re.compile(r"\{\{([a-zA-Z0-9_]+)\}\}")


def load_schema_text(schema_path: Path = SCHEMA_PATH) -> str:
    """Load the shared output JSON schema as formatted text."""
    return schema_path.read_text(encoding="utf-8").strip()


def list_available_templates(prompts_dir: Path = PROMPTS_DIR) -> list[dict[str, str]]:
    """Return metadata for all versioned task prompt templates in prompts/."""
    templates: list[dict[str, str]] = []
    if not prompts_dir.exists():
        return templates
    for path in sorted(prompts_dir.glob("*_v*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        templates.append(
            {
                "template_id": data["template_id"],
                "task_type": data["task_type"],
                "version": data["version"],
                "file": path.name,
            }
        )
    return templates


def load_template(
    task_type: str,
    template_version: str = "v1",
    prompts_dir: Path = PROMPTS_DIR,
) -> dict[str, Any]:
    """Load a versioned JSON prompt template by task_type and version."""
    filename = f"{task_type}_{template_version}.json"
    path = prompts_dir / filename
    if not path.exists():
        raise FileNotFoundError(
            f"Prompt template not found: {path}. Expected one of {[t['file'] for t in list_available_templates(prompts_dir)]}"
        )
    return json.loads(path.read_text(encoding="utf-8"))


def render_template(template_text: str, variables: dict[str, str]) -> str:
    """Substitute {{variable}} placeholders strictly; fail fast if any variable is missing."""

    def _replace(match: re.Match[str]) -> str:
        key = match.group(1)
        if key not in variables:
            raise KeyError(f"Missing template variable '{{{{{key}}}}}' during prompt rendering.")
        return variables[key]

    return _PLACEHOLDER_PATTERN.sub(_replace, template_text)


def load_before_after_cases(prompts_dir: Path = PROMPTS_DIR) -> list[dict[str, Any]]:
    """Load Before/After prompt comparison cases from prompts/before_after_cases.json."""
    path = prompts_dir / "before_after_cases.json"
    return json.loads(path.read_text(encoding="utf-8"))


def build_naive_before_prompt(task_type: str, before_prompt_text: str) -> PromptBundle:
    """Construct an unstructured 'Before' prompt (no R/C/T, no XML, no embedded JSON schema)."""
    return PromptBundle(
        template_id=f"{task_type}_before_v0",
        template_version="v0-before",
        system_prompt="You are a helpful coding assistant. Answer the user's coding question.",
        user_prompt=before_prompt_text,
    )


def build_prompt(
    task_type: str,
    safe_input: str,
    template_version: str = "v1",
    prompts_dir: Path = PROMPTS_DIR,
    schema_path: Path = SCHEMA_PATH,
) -> PromptBundle:
    """Build an R/C/T + XML + Schema-embedded PromptBundle from versioned templates."""
    template = load_template(task_type=task_type, template_version=template_version, prompts_dir=prompts_dir)
    schema_text = load_schema_text(schema_path=schema_path)

    variables = {
        "task_type": task_type,
        "template_version": template["version"],
        "input_text": safe_input,
        "discount_contract": DISCOUNT_SIGNATURE_DOC,
        "output_schema": schema_text,
    }

    system_prompt = render_template(template["system_template"], variables)
    user_prompt = render_template(template["user_template"], variables)

    return PromptBundle(
        template_id=template["template_id"],
        template_version=template["version"],
        system_prompt=system_prompt,
        user_prompt=user_prompt,
    )


def build_retry_prompt(
    original_bundle: PromptBundle,
    previous_raw_output: str,
    errors: list[ValidationErrorItem],
) -> PromptBundle:
    """Build a bounded-retry prompt injecting exact Step 6 JSON validation feedback."""
    if errors:
        error_lines = "\n".join(
            f"- [{err.error_type}] field='{err.field_name}': {err.message}"
            for err in errors
        )
    else:
        error_lines = "- [syntax] field='$': Output did not match schemas/output_schema.json."

    truncated_prev = previous_raw_output.strip()
    if len(truncated_prev) > 1200:
        truncated_prev = truncated_prev[:1200] + "\n... [truncated]"

    retry_user = (
        f"{original_bundle.user_prompt}\n\n"
        "<retry_feedback>\n"
        "Your previous response failed JSON Schema validation and was rejected.\n"
        "<previous_invalid_output>\n"
        f"{truncated_prev}\n"
        "</previous_invalid_output>\n"
        "<validation_errors>\n"
        f"{error_lines}\n"
        "</validation_errors>\n"
        "<repair_instructions>\n"
        "Fix ALL validation errors listed above. Output ONLY a single raw JSON object matching <output_schema>. "
        "Do NOT wrap in ```json markdown fences or include any text outside the JSON.\n"
        "</repair_instructions>\n"
        "</retry_feedback>"
    )

    return PromptBundle(
        template_id=original_bundle.template_id,
        template_version=original_bundle.template_version,
        system_prompt=original_bundle.system_prompt,
        user_prompt=retry_user,
    )
