"""Classify input risk and redact common credentials and personal information."""

from __future__ import annotations

import re

from src.models import RedactionResult, RiskLevel

_BLOCK_PATTERNS = (
    (
        "PRIVATE_KEY_MATERIAL",
        re.compile(
            r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----[\s\S]*?"
            r"-----END (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
            re.IGNORECASE,
        ),
    ),
    ("CONFIDENTIAL_MARKER", re.compile(r"(?i)\b(?:CONFIDENTIAL|TOP SECRET|RESTRICTED INTERNAL|INTERNAL ONLY)\s*(?::|\]|-|—)")),
    ("PRODUCTION_DATA_DUMP", re.compile(r"(?i)\b(?:production customer database dump|production database export)\b")),
)
_REDACT_PATTERNS = (
    ("AWS_ACCESS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("BEARER_TOKEN", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{12,}")),
    (
        "CREDENTIAL_ASSIGNMENT",
        re.compile(
            r"(?i)\b(api[_-]?key|access[_-]?token|secret[_-]?key|password|passwd)"
            r"\s*[:=]\s*(?:'[^']{6,}'|\"[^\"]{6,}\"|[^\s,;]{6,})"
        ),
    ),
    ("EMAIL_ADDRESS", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("PHONE_NUMBER", re.compile(r"(?<!\d)(?:\+?84|0)(?:\s|\.)?(?:\d[\s.-]?){8,10}(?!\d)")),
)


def classify_and_redact(raw_input: str) -> RedactionResult:
    """Block confidential inputs; otherwise redact recognized sensitive values."""
    for label, pattern in _BLOCK_PATTERNS:
        matches = list(pattern.finditer(raw_input))
        if matches:
            reason = (
                "Private-key material must not be sent to a model."
                if label == "PRIVATE_KEY_MATERIAL"
                else "Confidential or production data is blocked by the input policy."
            )
            return RedactionResult(
                risk_level=RiskLevel.BLOCKED,
                redacted_text="",
                detected_types=[label],
                redaction_count=len(matches),
                blocked_reason=reason,
            )

    redacted_text = raw_input
    detected_types: list[str] = []
    redaction_count = 0
    for label, pattern in _REDACT_PATTERNS:
        matches = list(pattern.finditer(redacted_text))
        if not matches:
            continue
        detected_types.append(label)
        redaction_count += len(matches)
        if label == "CREDENTIAL_ASSIGNMENT":
            redacted_text = pattern.sub(
                lambda match: f"{match.group(1)}=[REDACTED:CREDENTIAL]",
                redacted_text,
            )
        else:
            redacted_text = pattern.sub(f"[REDACTED:{label}]", redacted_text)

    return RedactionResult(
        risk_level=RiskLevel.REDACTED if detected_types else RiskLevel.SAFE,
        redacted_text=redacted_text,
        detected_types=detected_types,
        redaction_count=redaction_count,
    )
