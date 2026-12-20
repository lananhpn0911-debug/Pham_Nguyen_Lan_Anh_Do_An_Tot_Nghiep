import sqlite3

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QProgressBar,
    QScrollArea,
    QStackedWidget,
)

from database import repository as repo
from services.auth_service import authenticate
from services.manual_export import safe
from ui import pages
from ui.jobs import Job
from ui.widgets import box, button, combo, text

PAGES = [
    "Tổng quan",
    "Dự án",
    "Sinh Test Case",
    "Requirements",
    "Business Rules",
    "Test Scenarios",
    "Manual Test",
    "Automation Design",
    "UAT",
    "Test Plan",
    "Test Data",
    "Traceability Matrix",
    "Review Center",
    "Export Center",
    "Lịch sử",
    "Cài đặt",
]


def brand(layout):
    row = box(layout, True)
    logo = text(row, "")
    logo.setPixmap(QApplication.windowIcon().pixmap(36, 36))
    text(row, "TestGen AI", "brand")
    row.addStretch()


class Login(QDialog):
    def __init__(self):
        super().__init__()
        self.job = None
        self.setWindowTitle("TestGen AI  •  Windows Desktop Edition")
        self.resize(960, 600)
        self.move(self.screen().availableGeometry().center() - self.rect().center())
        root = QHBoxLayout(self)
        root.setContentsMargins(42, 38, 42, 38)
        root.setSpacing(32)
        left = box(root)
        brand(left)
        left.addStretch()
        text(left, "KIỂM THỬ PHẦN MỀM    /    V2.0", "muted")
        text(left, "Từ đặc tả đến\nbộ kiểm thử.", "hero")
        text(
            left,
            "Phân tích SRS, thiết kế Test Case và\nđối chiếu từng yêu cầu trong một ứng dụng.",
            "muted",
        )
        left.addStretch()
        text(left, "Windows Desktop Edition", "muted")
        right = box(root, False, "panel", 30, 9)
        root.setStretch(0, 1)
        root.setStretch(1, 1)
        right.addStretch()
        self.title = text(right, "Đăng nhập", "title")
        text(right, "Email", "muted")
        self.email = QLineEdit()
        self.email.setPlaceholderText("name@example.com")
        right.addWidget(self.email)
        text(right, "Mật khẩu", "muted")
        self.password = QLineEdit()
        self.password.setPlaceholderText("8–256 ký tự")
        self.confirm = QLineEdit()
        self.confirm.setPlaceholderText("Nhập lại mật khẩu")
        for w in [self.password, self.confirm]:
            w.setEchoMode(QLineEdit.Password)
            right.addWidget(w)
        self.confirm.hide()
        reveal = QCheckBox("Hiển thị mật khẩu")
        right.addWidget(reveal)
        reveal.toggled.connect(
            lambda on: [
                w.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password)
                for w in (self.password, self.confirm)
            ]
        )
        self.error = text(right, "", "error")
        self.error.setWordWrap(True)
        self.submit = button(right, "Đăng nhập", self.enter, "primary")
        self.submit.setDefault(True)
        self.switch = button(right, "Tạo tài khoản", self.toggle)
        button(right, "Nhập SQLite từ bản cũ", self.import_db, "nav")
        right.addStretch()
        self.register = False

    def import_db(self):
        from pathlib import Path

        from PySide6.QtWidgets import QFileDialog

        from services.desktop import import_legacy

        path = QFileDialog.getOpenFileName(
            self, "Chọn dữ liệu cũ", "", "SQLite (*.sqlite *.db)"
        )[0]
        if path and not self.job:
            self.begin(lambda _: import_legacy(Path(path)))

    def toggle(self):
        self.register = not self.register
        self.confirm.setVisible(self.register)
        self.error.clear()
        self.title.setText("Đăng ký" if self.register else "Đăng nhập")
        self.submit.setText(self.title.text())
        self.switch.setText("Quay lại đăng nhập" if self.register else "Tạo tài khoản")

    def enter(self):
        """Derive password hashes off the GUI thread and reject repeat submits."""
        if self.job:
            return
        if self.register and self.password.text() != self.confirm.text():
            self.error.setText("Mật khẩu không khớp.")
            return
        args = self.email.text(), self.password.text(), self.register
        self.begin(lambda _: authenticate(*args))

    def begin(self, task):
        self.setEnabled(False)
        self.job = Job(task)
        self.job.finished.connect(self.complete)
        self.job.start()

    def reject(self):
        if not self.job:
            super().reject()

    def complete(self):
        job, self.job = self.job, None
        self.setEnabled(True)
        job.deleteLater()
        self.password.clear()
        self.confirm.clear()
        if job.error:
            self.error.setText(job.error)
        elif job.result is None:
            self.error.setText("Đã nhập dữ liệu. Hãy đăng nhập.")
        else:
            self.uid = job.result
            self.accept()


class Window(QMainWindow):
    def __init__(self, uid, email):
        super().__init__()
        self.uid, self.email = uid, email
        self.job = None
        self.pid = None
        self.logout = False
        self.closing = False
        self.pending = {}
        self.reviews = {}
        self.setWindowTitle("TestGen AI   •   Windows Desktop Edition")
        self.resize(1310, 790)
        self.resize(self.size().boundedTo(self.screen().availableGeometry().size()))
        root = box(None, True, "page", 0, 0)
        self.setCentralWidget(root.parentWidget())
        side = box(root, False, "sidebar", 13, 6)
        side.parentWidget().setFixedWidth(222)
        brand(side)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        side.addWidget(scroll, 1)
        links = box(None, False, "sidebar", 3, 2)
        scroll.setWidget(links.parentWidget())
        self.nav = []
        for i, n in enumerate(PAGES):
            b = button(links, n, lambda j=i: self.go(j), "nav", i)
            b.setCheckable(True)
            self.nav.append(b)
        links.addStretch()
        account = text(side, email, "muted")
        account.setToolTip(email)
        button(side, "Đăng xuất", self.signout, "nav", 16)
        self.body = box(root, False, "page", 0, 0)
        root.setStretch(1, 1)
        top = box(self.body, True, "top", 16)
        self.title = text(top, "", "title")
        top.addStretch()
        text(top, "DỰ ÁN", "muted")
        self.projects = combo([])
        self.projects.setMinimumWidth(240)
        self.projects.setMaximumWidth(360)
        top.addWidget(self.projects)
        self.projects.currentIndexChanged.connect(self.select_project)
        self.stack = QStackedWidget()
        self.body.addWidget(self.stack, 1)
        self.busy = box(self.body, True, "panel", 10)
        self.stage = text(self.busy, "")
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)
        self.busy.addWidget(self.progress, 1)
        self.cancel = button(self.busy, "Hủy tác vụ", self.abort, "danger")
        self.busy.parentWidget().hide()
        self.index = 0
        self.refresh("Sẵn sàng   ·   Windows Desktop Edition   /   2.0")

    def signout(self):
        if not self.job:
            self.logout = True
            self.close()

    def closeEvent(self, event):
        if self.job:
            self.closing = True
            self.abort()
            event.ignore()
            return
        event.accept()
        QApplication.quit()

    def guard(self, fn):
        try:
            return fn()
        except sqlite3.IntegrityError:
            msg = "Trùng tên, nội dung hoặc liên kết không hợp lệ."
        except Exception as exc:  # noqa: BLE001 - redact provider errors
            msg = (
                safe(str(exc))[:350]
                if type(exc) is ValueError
                else "Không thể hoàn tất. Kiểm tra dữ liệu và quyền truy cập."
            )
        QMessageBox.warning(self, "TestGen AI", msg)

    def action(self, bar, title, fn, style=""):
        return button(bar, title, lambda: self.guard(fn), style)

    def refresh(self, message="Đã lưu."):
        self.items = repo.projects(self.uid)
        self.projects.blockSignals(True)
        self.projects.clear()
        for item in self.items:
            self.projects.addItem(item["name"], item["id"])
        self.projects.setCurrentIndex(max(0, self.projects.findData(self.pid)))
        self.projects.blockSignals(False)
        self.select_project()
        self.statusBar().showMessage(message)

    def select_project(self):
        self.pid = self.projects.currentData()
        self.project = next((x for x in self.items if x["id"] == self.pid), {})
        self.go(self.index)

    def go(self, i):
        if self.job:
            return
        self.cases = None
        if i != 6:
            self.trace_target = None
        self.index = i
        for j, b in enumerate(self.nav):
            b.setChecked(i == j)
        self.title.setText(PAGES[i])
        old = self.stack.currentWidget()
        if old:
            self.stack.removeWidget(old)
            old.deleteLater()
        area = QScrollArea()
        area.setWidgetResizable(True)
        layout = box(None, False, "page", 22, 14)
        area.setWidget(layout.parentWidget())
        self.stack.addWidget(area)
        if not self.pid and i not in (0, 1, 14, 15):
            text(layout, "Tạo dự án đầu tiên để bắt đầu.", "section")
            self.action(
                layout, "Tạo dự án", lambda: pages.project_edit(self), "primary"
            )
            layout.addStretch()
        else:
            self.guard(lambda: pages.render(self, layout, i))

    def start(self, task, callback):
        if self.job:
            return
        self.stack.setEnabled(False)
        self.projects.setEnabled(False)
        self.centralWidget().layout().itemAt(0).widget().setEnabled(False)
        self.busy.parentWidget().show()
        self.cancel.setEnabled(True)
        self.callback = callback
        self.job = Job(task)
        self.job.progress.connect(self.update_progress)
        self.job.finished.connect(self.finished)
        self.job.start()

    def update_progress(self, step):
        if not self.job or self.job.stop.is_set():
            return
        labels = {
            "Manual Generation": "Test Case Generation",
            "Review": "AI Review",
            "Repair": "Targeted Repair",
            "Python Validation": "Quality Validation",
        }
        if step in ("Gửi yêu cầu AI", "Đã nhận phản hồi"):
            self.statusBar().showMessage(step)
        else:
            self.stage.setText(labels.get(step, step)[:80])

    def abort(self):
        if self.job:
            self.job.stop.set()
            self.cancel.setEnabled(False)
            self.stage.setText("Đang hủy · chờ thao tác hiện tại kết thúc")

    def finished(self):
        job, self.job = self.job, None
        self.busy.parentWidget().hide()
        self.projects.setEnabled(True)
        self.centralWidget().layout().itemAt(0).widget().setEnabled(True)
        self.stack.setEnabled(True)
        callback, self.callback = self.callback, None
        self.statusBar().showMessage("Sẵn sàng")
        if self.closing:
            job.deleteLater()
            self.close()
            return
        if job.error:
            self.statusBar().showMessage(job.error)
            if not job.stop.is_set():
                QMessageBox.warning(self, "Tác vụ", job.error)
        else:
            self.guard(lambda: callback(job.result))
        job.result = None
        job.deleteLater()
