"""Tests for structured log output."""

import json
import logging

from config.logging import JsonFormatter


def test_json_formatter_emits_structured_log_fields():
    """A formatted log record is parseable JSON with the expected fields."""
    record = logging.LogRecord(
        name="djanki.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="request %s",
        args=("completed",),
        exc_info=None,
    )

    payload = json.loads(JsonFormatter().format(record))

    assert payload["level"] == "INFO"
    assert payload["logger"] == "djanki.test"
    assert payload["message"] == "request completed"
    assert payload["timestamp"].endswith("+00:00")
