"""Logging setup with a filter that masks obvious secrets."""

import logging
import re

_SECRET_PATTERN = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization)(\s*[=:]\s*)(\S+)"
)


# API keys that appear on their own (Groq gsk_..., OpenAI sk-..., bearer tokens).
_KEY_PATTERN = re.compile(r"\b(?:gsk_|sk-|sk_)[A-Za-z0-9_\-]{12,}|(?i:bearer)\s+[A-Za-z0-9._\-]{12,}")


class RedactSecretsFilter(logging.Filter):
    """Masks values that look like `password=...`, `token: ...` in log messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = _KEY_PATTERN.sub("***", _SECRET_PATTERN.sub(r"\1\2***", message))
        if redacted != message:
            record.msg = redacted
            record.args = None
        return True


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s", "%H:%M:%S")
    )
    handler.addFilter(RedactSecretsFilter())

    root = logging.getLogger("alexa")
    root.handlers[:] = [handler]
    root.setLevel(level)
    root.propagate = False
