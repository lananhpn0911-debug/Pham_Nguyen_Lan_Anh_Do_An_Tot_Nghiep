from unittest.mock import patch

import pytest

from config import settings
from core.ai_client import AIClient, check_url


@patch("core.ai_client.OpenAI")
def test_probe(sdk):
    api = AIClient("fake", "https://example.org/v1", "demo", 0.2, 4096, 30)
    send = sdk.return_value.chat.completions.create
    send.return_value.choices.__getitem__.return_value.message.content = "ok"
    assert api.chat("", "Xin chào!", True) == "ok"
    send.assert_called_once_with(
        model="demo", messages=[{"role": "user", "content": "Xin chào!"}]
    )
    send.side_effect = RuntimeError("sensitive")
    with pytest.raises(ValueError) as exc:
        api.chat("", "test")
    assert "sensitive" not in str(exc.value)


def test_url(monkeypatch):
    for x in ["http://example.com", "https://user@example.com", "https://x?a=b"]:
        with pytest.raises(ValueError):
            check_url(x)
    monkeypatch.setattr(settings, "DEV", False)
    monkeypatch.setattr(settings, "ALLOWED", {"https://example.org"})
    with pytest.raises(ValueError):
        check_url("http://localhost:11434/v1")
    assert check_url("https://example.org/") == "https://example.org"
