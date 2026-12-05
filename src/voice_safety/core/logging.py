import logging
import sys

from voice_safety.core.config import get_settings


class RedactingFilter(logging.Filter):
    """Drop obvious PAN/Aadhaar/card-like tokens from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _redact(record.msg)
        if isinstance(record.args, dict):
            record.args = {k: (_redact(v) if isinstance(v, str) else v) for k, v in record.args.items()}
        elif isinstance(record.args, tuple):
            record.args = tuple(_redact(a) if isinstance(a, str) else a for a in record.args)
        return True


def _redact(text: str) -> str:
    import re

    text = re.sub(r"\b\d{12,19}\b", "[REDACTED]", text)
    text = re.sub(r"\b[A-Z]{5}\d{4}[A-Z]\b", "[REDACTED]", text)
    return text


def configure_logging() -> None:
    settings = get_settings()
    handler = logging.StreamHandler(sys.stdout)
    handler.addFilter(RedactingFilter())
    logging.basicConfig(
        level=settings.log_level.upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        handlers=[handler],
        force=True,
    )
