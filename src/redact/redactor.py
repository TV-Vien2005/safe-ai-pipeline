"""Step 2: Classify & Redact Sensitive Data (Owner: Vien).

Two-tier security classifier & redactor:
  Tier 1 (BLOCKED): Prohibited secrets/credentials (API keys, passwords, JWT secrets,
                    session tokens, private keys) -> STOP pipeline immediately.
  Tier 2 (REDACTED): PII & internal infrastructure (email, VN phone, CCCD, private IP/CIDR,
                     internal URLs/domains/registry, server paths) -> replace with
                     consistent <PLACEHOLDER> tokens and continue safely.
  Tier 3 (SAFE): Clean technical input -> pass through unchanged.
"""

from __future__ import annotations

import re

from src.models import RedactionResult, RiskLevel

# Tier 1: Prohibited secrets -> BLOCK pipeline immediately (no LLM call)
BLOCKED_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "PRIVATE_KEY",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
        "<BLOCKED_PRIVATE_KEY>",
    ),
    (
        "API_KEY",
        re.compile(r"\b(?:sk|pk|ghp|AKIA)[A-Za-z0-9_-]{8,}\b"),
        "<BLOCKED_API_KEY>",
    ),
    (
        "API_KEY",
        re.compile(r"(?i)(\bapi[_-]?key\s*[:=]\s*['\"]?)([A-Za-z0-9_-]{8,})(['\"]?)"),
        r"\1<BLOCKED_API_KEY>\3",
    ),
    (
        "PASSWORD",
        re.compile(r"(?i)(\b(?:db_)?(?:password|passwd|pwd)\s*[:=]\s*['\"]?)([^\s'\"]{4,})(['\"]?)"),
        r"\1<BLOCKED_PASSWORD>\3",
    ),
    (
        "JWT_SECRET",
        re.compile(r"(?i)(\b(?:jwt_secret|secret_key|client_secret)\s*[:=]\s*['\"]?)([^\s'\"]{4,})(['\"]?)"),
        r"\1<BLOCKED_SECRET>\3",
    ),
    (
        "SESSION_TOKEN",
        re.compile(r"(?i)(\b(?:session_token|access_token|auth_token)\s*[:=]\s*['\"]?)([A-Za-z0-9._-]{8,})(['\"]?)"),
        r"\1<BLOCKED_TOKEN>\3",
    ),
]

# Tier 2: Redactable PII & internal infrastructure -> replace with <PLACEHOLDER>
# Order matters: longer/more specific patterns MUST run before shorter ones!
REDACTION_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    (
        "INTERNAL_URL",
        re.compile(r"https?://[a-zA-Z0-9.-]+\.(?:internal|local|corp)(?::\d+)?(?:/[^\s'\"]*)?"),
        "<STAGING_ENDPOINT>",
    ),
    (
        "CONTAINER_REGISTRY",
        re.compile(r"\b[a-zA-Z0-9.-]*registry\.[a-zA-Z0-9.-]+/[^\s'\"]+"),
        "<CONTAINER_REGISTRY>/<PROJECT>/<APP>:<TAG>",
    ),
        (
        "INTERNAL_NETWORK",
        re.compile(r"\b(?:10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}/\d{1,2}\b"),
        "<INTERNAL_NETWORK>",
    ),
    (
        "INTERNAL_IP",
        re.compile(r"\b(?:10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}\b"),
        "<DB_HOST>",
    ),
    (
        "INTERNAL_PORT",
        re.compile(r"(?i)(\b(?:db_)?port\s*[:=]\s*)(\d{2,5})\b"),
        r"\1<DB_PORT>",
    ),
    (
        "INTERNAL_DOMAIN",
        re.compile(r"\b[a-zA-Z0-9.-]+\.(?:internal|local|corp)\b"),
        "<INTERNAL_HOST>",
    ),
    (
        "SERVER_PATH",
        re.compile(r"/app/[a-zA-Z0-9_.-]+/([a-zA-Z0-9_.-]+\.[a-zA-Z0-9]+)"),
        r"/app/<MODULE>/\1",
    ),
    (
        "EMAIL",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "<CUSTOMER_EMAIL>",
    ),
    (
        "PHONE_VN",
        re.compile(r"(?<!\d)(?:\+84|0)(?:3|5|7|8|9)\d{8}(?!\d)"),
        "<PHONE_NUMBER>",
    ),
    (
        "CCCD",
        re.compile(r"\b0\d{11}\b"),
        "<NATIONAL_ID>",
    ),
]


def _add_unique(items: list[str], value: str) -> None:
    if value not in items:
        items.append(value)


def classify_and_redact(raw_input: str) -> RedactionResult:
    """Classify input into SAFE / REDACTED / BLOCKED and mask sensitive tokens."""
    if not isinstance(raw_input, str):
        return RedactionResult(
            risk_level=RiskLevel.SAFE,
            redacted_text="",
            detected_types=[],
            redaction_count=0,
            blocked_reason="",
        )

    text = raw_input
    blocked_types: list[str] = []
    detected_types: list[str] = []
    total_count = 0

    # Tier 1: Scan & mask prohibited secrets first
    for label, pattern, replacement in BLOCKED_PATTERNS:
        text, count = pattern.subn(replacement, text)
        if count > 0:
            total_count += count
            _add_unique(blocked_types, label)
            _add_unique(detected_types, label)

    # Tier 2: Also redact PII / internal infra (keeps audit logs clean even when blocked)
    for label, pattern, replacement in REDACTION_PATTERNS:
        text, count = pattern.subn(replacement, text)
        if count > 0:
            total_count += count
            _add_unique(detected_types, label)

    if blocked_types:
        return RedactionResult(
            risk_level=RiskLevel.BLOCKED,
            redacted_text=text,
            detected_types=detected_types,
            redaction_count=total_count,
            blocked_reason=f"Prohibited secret/credential detected: {', '.join(blocked_types)}",
        )

    if total_count > 0:
        return RedactionResult(
            risk_level=RiskLevel.REDACTED,
            redacted_text=text,
            detected_types=detected_types,
            redaction_count=total_count,
            blocked_reason="",
        )

    return RedactionResult(
        risk_level=RiskLevel.SAFE,
        redacted_text=raw_input,
        detected_types=[],
        redaction_count=0,
        blocked_reason="",
    )