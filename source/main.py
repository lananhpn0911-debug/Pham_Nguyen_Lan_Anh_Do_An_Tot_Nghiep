import ctypes
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMessageBox

from config.settings import ROOT
from services.desktop import prepare
from ui.windows import Login, Window


def main():
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("TestGenAI.Windows.2")
    app = QApplication(sys.argv)
    app.setApplicationName("TestGen AI")
    app.setWindowIcon(QIcon(str(ROOT / "assets/TestGenAI.ico")))
    app.setStyle("Fusion")
    app.setStyleSheet((ROOT / "assets/desktop.qss").read_text("utf8"))
    app.setQuitOnLastWindowClosed(False)
    try:
        prepare()
    except Exception:  # noqa: BLE001 - public boundary hides sensitive diagnostics
        QMessageBox.critical(
            None,
            "TestGen AI",
            "Không khởi tạo được SQLite. Kiểm tra quyền AppData và bản sao dữ liệu.",
        )
        return 1
    while True:
        login = Login()
        if not login.exec():
            return 0
        window = Window(login.uid, login.email.text().strip())
        window.show()
        app.exec()
        if not window.logout:
            return 0
        window.deleteLater()


if __name__ == "__main__":
    sys.exit(main())
