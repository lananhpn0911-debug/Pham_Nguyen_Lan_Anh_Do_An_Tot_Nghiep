import pytest

from core.validators import validate
from services.auth_service import authenticate


def test_links(records):
    rows = records["test_cases"]
    with pytest.raises(ValueError):
        validate("test_cases", rows * 2, records)
    rows[0]["requirement_id"] = "missing"
    with pytest.raises(ValueError):
        validate("test_cases", rows, records)


def test_password(project):
    uid = authenticate("user@example.org", "12345678", True)
    assert authenticate("USER@example.org", "12345678", False) == uid
    with pytest.raises(ValueError):
        authenticate("user@example.org", "12345678", True)
    with pytest.raises(ValueError):
        authenticate("user@example.org", "12345679", False)
