from __future__ import annotations

"""Header redaction used before anything is written to a log."""

from typing import Mapping

# Authorization and every signing header are secret-shaped: their values must
# never reach a log line, a traceback or an error report.
SENSITIVE_HEADERS = frozenset({
    "authorization",
    "x-actor-secret",
    "x-actor-sig",
    "x-actor-signature",
    "x-actor-nonce",
})


def redact_headers(headers: Mapping[str, str]) -> dict[str, str]:
    """Return lowercase header names with sensitive values replaced."""
    safe: dict[str, str] = {}
    for key, value in headers.items():
        name = key.lower()
        safe[name] = "[REDACTED]" if name in SENSITIVE_HEADERS else value
    return safe
