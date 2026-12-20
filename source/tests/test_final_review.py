"""Offline regression tests for desktop resource ownership and validation."""

import json
import sqlite3
from unittest.mock import Mock, patch

import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog

from config import settings
from core.ai_client import AIClient
from core.stages import batches, encode
from database import repository as repo
from services import desktop
from services.compact import designs
from services.review_service import review
from ui.jobs import Cancelled
from ui.widgets import edit
from ui.windows import Login, Window


def test_batches_unchanged():
    rows = [{"unicode": "đ" * n} for n in (2, 4, 11950, 12001, 3, 4, 5)]
    groups = list(batches(rows, 2))
    assert [r for group in groups for r in group] == rows
    assert all(len(g) <= 2 and (len(g) == 1 or len(encode(g)) <= 12000) for g in groups)


def test_review_bad_response(records):
    api = Mock()
    api.chat.side_effect = ['{"unexpected":true}', '{"issues":[]}']
    assert not review(api, records, {})["issues"]
    assert api.chat.call_count == 2


def test_design_malformed(records):
    c = records["test_cases"][0]
    key = c["test_case_id"]
    api = Mock()
    api.chat.side_effect = [
        json.dumps({key: {"automation_steps": "act"}}),
        json.dumps(
            {key: {"automation_steps": "act", "automation_assertions": "check"}}
        ),
    ]
    designs(api, dict(records, _options={}), "auto", {key: {"status": "Validated"}})
    assert c["automation_assertions"] == "check" and api.chat.call_count == 2


@pytest.mark.parametrize("error", [Cancelled, ValueError])
def test_pool_closed(error):
    api = Mock()
    with pytest.raises(error), desktop.session(api, lambda _: None):
        raise error
    api.close.assert_called_once()


@patch("core.ai_client.OpenAI")
def test_block_json_secret(sdk):
    api = AIClient("dummy", "https://example.org/v1", "offline", 0.2, 1000, 30)
    with pytest.raises(ValueError):
        api.chat("", json.dumps({"api_key": "test-only-value"}))
    sdk.return_value.chat.completions.create.assert_not_called()
    api.close()
    sdk.return_value.close.assert_called_once()


def test_history_scope(project):
    for i in range(9):
        repo.project_edit(1, f"Item {i}", "")
    assert repo.history(1, 6) == repo.history(1)[:6]
    assert not repo.history(2, 6)


def test_invalid_import_keeps_db(project, tmp_path):
    original = settings.DB.read_bytes()
    src = tmp_path / "broken.sqlite"
    src.write_bytes(b"broken")
    with pytest.raises(sqlite3.DatabaseError):
        desktop.import_legacy(src)
    assert settings.DB.read_bytes() == original and not list(tmp_path.glob("*.import"))


def test_import_protects_accounts(project, tmp_path):
    src = tmp_path / "other.sqlite"
    desktop.migrate(settings.DB, src)
    with pytest.raises(ValueError, match="trống"):
        desktop.import_legacy(src)
    assert repo.projects(1)[0]["id"] == project and not list(tmp_path.glob("*.import"))


def test_export_cancel(tmp_path, records):
    path = tmp_path / "original.xlsx"
    path.write_bytes(b"original")

    def cancel(step):
        if "lưu" in step:
            raise Cancelled

    with pytest.raises(Cancelled):
        desktop.export(path, records, "Test Suite", "demo", "2026-12-18", cancel)
    assert path.read_bytes() == b"original" and not list(tmp_path.glob("*.tmp"))


def test_login_repeated_submit(project, qtbot):
    w = Login()
    qtbot.addWidget(w)
    w.toggle()
    w.email.setText("desktop@example.org")
    w.password.setText("fixture-only")
    w.confirm.setText("fixture-only")
    w.enter()
    first = w.job
    w.enter()
    assert w.job is first
    qtbot.waitUntil(lambda: w.job is None, timeout=10000)
    assert w.uid and not w.password.text()


def test_edit_disposed(qtbot, project):
    win = Window(1, "demo@example.org")
    qtbot.addWidget(win)
    QTimer.singleShot(0, lambda: win.findChild(QDialog).reject())
    assert edit(win, "Test", {"Tên": "Demo"}) is None
    qtbot.waitUntil(lambda: not win.findChildren(QDialog))


def test_large_quality_thread(project, qtbot, records, monkeypatch):
    import threading

    from services import quality

    main = threading.get_ident()
    seen = []
    rows = [
        dict(
            records["test_cases"][0],
            test_case_id=f"C{i}",
            test_case_title=f"Case {i}",
            test_data=f"sample {i}",
        )
        for i in range(31)
    ]
    repo.save(
        1,
        project,
        repo.read(1, project),
        dict(records, test_cases=rows, test_data=[]),
        "QA",
    )
    original = quality.check

    def run(data):
        seen.append(threading.get_ident())
        return original(data)

    monkeypatch.setattr(quality, "check", run)
    win = Window(1, "test@example.org")
    qtbot.addWidget(win)
    win.go(6)
    qtbot.waitUntil(lambda: win.job is None, timeout=10000)
    assert seen and main not in seen and win.cases.proxy.rowCount() == 31
