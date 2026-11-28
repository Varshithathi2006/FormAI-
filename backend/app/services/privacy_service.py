import re

_SENSITIVE_VALUE_PATTERNS = (
    re.compile(r"(?<!\d)(?:\d[\s-]?){11}\d(?!\d)"),
    re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b", re.IGNORECASE),
    re.compile(
        r"\b(?:bank\s+account(?:\s+number)?|account\s+number|bank\s+credentials)\b"
        r"(?:\s+(?:is|number))?\s*[:=]?\s*[A-Za-z0-9-]{4,}",
        re.IGNORECASE,
    ),
    re.compile(
        r"\b(?:otp|pin|password|passcode|cvv|cvc)\b"
        r"(?:\s+(?:is|number|code))?\s*[:=]?\s*"
        r"[A-Za-z0-9@#$%^&*!_-]+",
        re.IGNORECASE,
    ),
)
_SENSITIVE_TERMS = re.compile(
    r"\b(?:aadhaar|aadhar|pan|otp|pin|password|passcode|cvv|cvc|"
    r"bank account number|bank credentials)\b",
    re.IGNORECASE,
)


def redact_sensitive_content(content: str) -> tuple[str, bool]:
    redacted = content
    for pattern in _SENSITIVE_VALUE_PATTERNS:
        redacted = pattern.sub("[redacted]", redacted)
    contains_sensitive_info = (
        redacted != content or bool(_SENSITIVE_TERMS.search(content))
    )
    return redacted, contains_sensitive_info
