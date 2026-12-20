import json
from threading import Event, get_ident
from unittest.mock import Mock

import pytest
from openpyxl import load_workbook
from PySide6.QtWidgets import QMessageBox, QPushButton

from config import settings
from database import repository as repo
from services import desktop
from services.auth_service import authenticate
from ui.windows import PAGES, Login, Window


@pytest.fixture
def window(project, qtbot, monkeypatch):
    monkeypatch.setattr(Window, "guard", lambda self, f: f())
    w = Window(1, "demo@example.org")
    qtbot.addWidget(w)
    w.show()
    return w


def click(w, title):
    next(
        x
        for x in w.stack.currentWidget().findChildren(QPushButton)
        if x.text() == title
    ).click()


def test_pages(window, qtbot):
    for i, name in enumerate(PAGES):
        window.nav[i].click()
        assert window.title.text() == name
        assert window.stack.count() == 1
    window.resize(1366, 768)
    window.resize(1920, 1080)
    window.signout()
    assert window.logout and not window.isVisible()


def test_account(project, qtbot):
    login = Login()
    qtbot.addWidget(login)
    login.toggle()
    login.email.setText("new@example.org")
    login.password.setText("test-pass")
    login.confirm.setText("test-pass")
    login.enter()
    qtbot.waitUntil(lambda: login.job is None, timeout=10000)
    assert login.uid == authenticate("new@example.org", "test-pass", False)


def test_secret(project):
    value = "test-only-dummy"
    desktop.vault(1, "demo", "https://example.org", value)
    assert desktop.vault(1, "demo", "https://example.org") == value
    assert not desktop.vault(2, "demo", "https://example.org")
    assert not desktop.vault(1, "demo", "https://other.org")
    assert (
        value.encode()
        not in next((settings.DB.parent / "credentials").glob("*.bin")).read_bytes()
    )


def test_restore(project, tmp_path, monkeypatch):
    dest = tmp_path / "restored.sqlite"
    assert desktop.migrate(settings.DB, dest)
    assert not desktop.migrate(settings.DB, dest)
    monkeypatch.setattr(settings, "DB", dest)
    assert repo.read(1, project)["documents"][0]["content"] == "Login"


def test_cancel(window, qtbot):
    gate = Event()
    main = get_ident()

    def work(report):
        assert get_ident() != main
        gate.wait(3)
        report("stopped")

    window.start(work, lambda _: pytest.fail("cancelled task committed"))
    job = window.job
    window.start(work, None)
    assert window.job is job and window.progress.isVisible()
    window.abort()
    gate.set()
    qtbot.waitUntil(lambda: window.job is None, timeout=5000)
    assert window.stack.isEnabled()


def test_generation(window, project, records, monkeypatch, qtbot):
    api = Mock()
    api.chat.side_effect = [
        json.dumps(records[t])
        for t in [
            "requirements",
            "test_scenarios",
            "test_cases",
            "test_data",
            "test_plans",
        ]
    ] + [json.dumps({"findings": [], "gaps": []})]
    monkeypatch.setattr(desktop, "active", lambda _: api)
    monkeypatch.setattr(
        QMessageBox, "warning", lambda *args: pytest.fail(str(args[-1]))
    )
    window.go(2)
    click(window, "03   Chạy AI Agent")
    qtbot.waitUntil(lambda: window.job is None, timeout=15000)
    assert window.index == 12
    window.go(6)
    assert window.cases.selected()["review_status"] == "Draft"
    click(window, "Phê duyệt")
    case = repo.read(1, project)["test_cases"][0]
    assert case["review_status"] == "Approved" and case["execution_status"] == "Not Run"
    click(window, "Từ chối")
    assert repo.read(1, project)["test_cases"][0]["review_status"] == "Rejected"


def test_parse_export(tmp_path, records, window, qtbot):
    f = tmp_path / "test.md"
    f.write_text("Sample SRS")
    path = tmp_path / "result.xlsx"

    def run(report):
        assert desktop.parse_files([f], report)[0][1] == "Sample SRS"
        return desktop.export(
            path, records, "Full Project", "Demo", "2026-12-18", report
        )

    result = []
    window.start(run, result.append)
    qtbot.waitUntil(lambda: window.job is None, timeout=15000)
    assert result == [path] and len(load_workbook(path).sheetnames) == 9


def test_settings(window, qtbot, monkeypatch):
    from PySide6.QtWidgets import QLineEdit

    from ui import options

    window.go(15)
    fields = window.stack.currentWidget().findChildren(QLineEdit)
    private = next(x for x in fields if x.echoMode() == QLineEdit.Password)
    fields[0].setText("QA")
    private.setText("fixture-only-no-live")
    click(window, "Lưu và kích hoạt")
    assert "QA" in repo.configs(1)
    assert "fixture-only" not in str(repo.configs(1))
    fake = Mock()
    monkeypatch.setattr(options, "client", lambda *_: fake)
    monkeypatch.setattr(QMessageBox, "information", lambda *_: None)
    click(window, "Test Connection")
    qtbot.waitUntil(lambda: window.job is None, timeout=5000)
    fake.chat.assert_called_once()


def test_projects(window, monkeypatch):
    from ui import pages

    monkeypatch.setattr(
        pages, "edit", lambda *args: {"Tên": "Second", "Mô tả": "Draft"}
    )
    pages.project_edit(window)
    pid = window.pid
    assert window.project["name"] == "Second"
    monkeypatch.setattr(
        pages, "edit", lambda *args: {"Tên": "Renamed", "Mô tả": "Description"}
    )
    pages.project_edit(window, window.project)
    assert window.project["id"] == pid and window.project["name"] == "Renamed"
    window.go(1)
    monkeypatch.setattr(pages, "yes", lambda *_: True)
    click(window, "Xóa")
    assert all(x["id"] != pid for x in repo.projects(1))


def test_upload(window, monkeypatch, tmp_path, qtbot):
    from PySide6.QtWidgets import QFileDialog

    file = tmp_path / "other.md"
    file.write_text("Example")
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *_: ([str(file)], ""))
    window.go(2)
    click(window, "Chọn tài liệu")
    qtbot.waitUntil(lambda: window.job is None, timeout=5000)
    click(window, "Lưu tài liệu")
    assert len(repo.read(1, window.pid)["documents"]) == 2


def test_key_reused_after_restart(window, qtbot, monkeypatch):
    from PySide6.QtWidgets import QLineEdit, QPushButton

    window.go(15)
    fields = window.stack.currentWidget().findChildren(QLineEdit)
    fields[0].setText("Local profile")
    key = next(x for x in fields if x.echoMode() == QLineEdit.Password)
    key.setText("local-fixture-only")
    click(window, "Lưu và kích hoạt")
    window.close()
    restored = Window(1, "demo@example.org")
    qtbot.addWidget(restored)
    restored.go(15)
    page = restored.stack.currentWidget()
    fields = page.findChildren(QLineEdit)
    key = next(x for x in fields if x.echoMode() == QLineEdit.Password)
    save = next(
        b for b in page.findChildren(QPushButton) if b.text() == "Lưu và kích hoạt"
    )
    assert not key.text() and "Đã lưu trên máy" in key.placeholderText()
    assert not save.isEnabled()
    factory = Mock()
    monkeypatch.setattr(desktop, "AIClient", factory)
    desktop.active(1)
    assert factory.call_args.kwargs["api_key"] == "local-fixture-only"
    key.setText("new-key-fixture")
    assert save.isEnabled()
    fields[1].setText("https://example.org/new")
    assert not key.text() and "Đã lưu trên máy" not in key.placeholderText()
