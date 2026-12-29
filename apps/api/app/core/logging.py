"""Structured logging setup with basic sensitive-key redaction."""

import logging
import re

REDACTED = "[REDACTED]"
_SENSITIVE_PATTERN = re.compile(
    r"(?i)(api[_-]?key|secret[_-]?key|password|authorization|bearer\s+[a-z0-9._-]+|seed[_-]?phrase|private[_-]?key)"
)


class RedactingFilter(logging.Filter):
    """Avoid leaking obvious credential fields into logs."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str) and _SENSITIVE_PATTERN.search(record.msg):
            record.msg = f"{REDACTED}: message suppressed by sensitive-pattern filter"
            record.args = ()
        return True


def configure_logging(level: str = "INFO") -> None:
    """Configure application root logger once."""
    root_logger = logging.getLogger()
    root_logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    if not any(isinstance(f, RedactingFilter) for f in root_logger.filters):
        root_logger.addFilter(RedactingFilter())
    if not root_logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            fmt="%(asctime)s level=%(levelname)s logger=%(name)s msg=%(message)s"
        )
        handler.setFormatter(formatter)
        root_logger.addHandler(handler)
