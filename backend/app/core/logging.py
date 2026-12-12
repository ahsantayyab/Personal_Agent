"""Logging setup with a filter that masks obvious secrets."""

import logging
import re

_SECRET_PATTERN = re.compile(
    r"(?i)\b(password|passwd|secret|token|api[_-]?key|authorization)(\s*[=:]\s*)(\S+)"
)


class RedactSecretsFilter(logging.Filter):
    """Masks values that look like `password=...`, `token: ...` in log messages."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        redacted = _SECRET_PATTERN.sub(r"\1\2***", message)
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

    root = logging.getLogger("aura")
    root.handlers[:] = [handler]
    root.setLevel(level)
    root.propagate = False
