"""Structured output validation against the project's JSON schema."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from jsonschema.exceptions import ValidationError as SchemaValidationError

from src.models import ValidationErrorItem, ValidationResult

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas" / "output_schema.json"
with SCHEMA_PATH.open(encoding="utf-8") as schema_file:
    OUTPUT_SCHEMA = json.load(schema_file)

_VALIDATOR = Draft202012Validator(OUTPUT_SCHEMA)
_LENGTH_RULES = {"minLength", "maxLength", "minItems", "maxItems"}


def _reject_non_json_constant(value: str) -> None:
    raise ValueError(f"{value} is not a valid JSON value.")


def _field_name(path: list[Any]) -> str:
    return "$" + "".join(f"[{part}]" if isinstance(part, int) else f".{part}" for part in path)


def _schema_error(error: SchemaValidationError) -> ValidationErrorItem:
    path = list(error.absolute_path)
    if error.validator == "required":
        missing_fields = [name for name in error.validator_value if name not in error.instance]
        message_fields = [name for name in missing_fields if f"'{name}'" in error.message]
        missing_field = (
            message_fields[0]
            if message_fields
            else (missing_fields[0] if missing_fields else "unknown")
        )
        path.append(missing_field)
        return ValidationErrorItem(
            "missing_field",
            _field_name(path),
            f"Required field '{missing_field}' is missing.",
        )

    field = _field_name(path)
    if error.validator == "enum":
        choices = ", ".join(repr(value) for value in error.validator_value)
        return ValidationErrorItem("enum", field, f"Expected one of: {choices}.")

    if error.validator in _LENGTH_RULES:
        if error.validator in {"minLength", "maxLength"}:
            actual_length = len(error.instance)
            unit = "characters"
        else:
            actual_length = len(error.instance)
            unit = "items"
        return ValidationErrorItem(
            "length",
            field,
            f"Must satisfy {error.validator}={error.validator_value}; received {actual_length} {unit}.",
        )

    if error.validator == "additionalProperties":
        extras = sorted(set(error.instance) - set(error.schema.get("properties", {})))
        return ValidationErrorItem("type", field, f"Unexpected field(s): {', '.join(extras)}.")

    if error.validator == "type":
        return ValidationErrorItem(
            "type",
            field,
            f"Expected {error.validator_value}; received {type(error.instance).__name__}.",
        )

    return ValidationErrorItem(
        "type",
        field,
        f"Schema rule '{error.validator}' failed.",
    )


def validate_output(raw_text: str) -> ValidationResult:
    """Parse and validate raw model output, retaining all actionable errors."""
    try:
        parsed = json.loads(raw_text, parse_constant=_reject_non_json_constant)
    except (json.JSONDecodeError, ValueError) as exc:
        return ValidationResult(
            is_valid=False,
            parsed_json=None,
            errors=[ValidationErrorItem("syntax", "$", f"Invalid JSON: {exc}")],
        )

    errors = sorted(
        (_schema_error(error) for error in _VALIDATOR.iter_errors(parsed)),
        key=lambda item: (item.field_name, item.error_type, item.message),
    )
    if errors:
        return ValidationResult(is_valid=False, parsed_json=None, errors=errors)
    if not isinstance(parsed, dict):
        return ValidationResult(
            is_valid=False,
            parsed_json=None,
            errors=[ValidationErrorItem("type", "$", "Expected a JSON object.")],
        )
    return ValidationResult(is_valid=True, parsed_json=parsed, errors=[])
