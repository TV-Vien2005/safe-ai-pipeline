"""Step 3 & 4: Prompt Builder & Versioned Prompt Library (Owner: Dat).

TODO (Dat - Phase 1):
- Create >= 3 versioned templates in prompts/ (debug, review, generate) using R/C/T + XML delimiters.
- Load template by task_type & template_version, render {{input_text}} and JSON schema constraints.
- Implement build_retry_prompt(...) when Step 6 returns invalid JSON errors.
"""

from src.models import PromptBundle, ValidationErrorItem


def build_prompt(task_type: str, safe_input: str, template_version: str = "v1") -> PromptBundle:
    """Kickoff stub: returns basic prompt bundle until Dat implements Phase 1."""
    return PromptBundle(
        template_id=f"{task_type}_{template_version}",
        template_version=template_version,
        system_prompt="You are a Senior Python Engineer. Return strictly valid JSON matching schemas/output_schema.json.",
        user_prompt=f"<input>\n{safe_input}\n</input>",
    )


def build_retry_prompt(
    original_bundle: PromptBundle,
    previous_raw_output: str,
    errors: list[ValidationErrorItem],
) -> PromptBundle:
    """Kickoff stub: appends JSON validation feedback for bounded retry."""
    error_lines = "\n".join(f"- [{e.error_type}] {e.field_name}: {e.message}" for e in errors)
    retry_user = (
        f"{original_bundle.user_prompt}\n\n"
        f"<validation_errors>\n{error_lines}\n</validation_errors>\n"
        "Fix all validation errors above and return ONLY raw JSON."
    )
    return PromptBundle(
        template_id=original_bundle.template_id,
        template_version=original_bundle.template_version,
        system_prompt=original_bundle.system_prompt,
        user_prompt=retry_user,
    )
