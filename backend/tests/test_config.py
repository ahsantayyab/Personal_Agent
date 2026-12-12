import logging

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.logging import RedactSecretsFilter


def test_rejects_unknown_timezone() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, timezone="Mars/Olympus_Mons")


def test_defaults_are_safe() -> None:
    settings = Settings(_env_file=None)
    assert settings.host == "127.0.0.1"  # never bind publicly by default
    assert not settings.is_production


def test_log_filter_masks_secrets() -> None:
    record = logging.LogRecord("alexa", logging.INFO, __file__, 1, "login password=%s", ("hunter2",), None)
    RedactSecretsFilter().filter(record)
    assert "hunter2" not in record.getMessage()
    assert "password=***" in record.getMessage()
