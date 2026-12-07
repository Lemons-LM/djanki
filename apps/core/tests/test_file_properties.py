"""Validation of the optional ``properties.file`` metadata object."""

import pytest

from apps.core.exceptions import ContentValidationError
from apps.core.services.content import default_properties, validate_properties


def test_validate_properties_accepts_file_metadata():
    """A file metadata object of strings is valid."""
    properties = default_properties("Example.png")
    properties["file"] = {
        "description": "A file",
        "license": "CC0-1.0",
        "author": "",
        "source": "",
    }

    assert validate_properties(properties)["file"]["license"] == "CC0-1.0"


def test_validate_properties_rejects_non_string_file_values():
    """Non-string metadata values are rejected."""
    properties = default_properties("Example.png")
    properties["file"] = {"license": 1}

    with pytest.raises(ContentValidationError):
        validate_properties(properties)
