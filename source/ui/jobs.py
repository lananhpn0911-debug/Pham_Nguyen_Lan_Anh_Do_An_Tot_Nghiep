from threading import Event

from PySide6.QtCore import QThread, Signal

from services.manual_export import safe


class Cancelled(Exception):
    pass


class Job(QThread):
    """One cooperative task. Results are consumed on the GUI thread."""

    progress = Signal(str)

    def __init__(self, task):
        super().__init__()
        self.task = task
        self.stop = Event()
        self.error = ""
        self.result = None

    def report(self, text):
        if self.stop.is_set():
            raise Cancelled
        self.progress.emit(text)

    def run(self):
        try:
            self.report("Bắt đầu")
            self.result = self.task(self.report)
        except Cancelled:
            self.error = "Đã hủy tác vụ."
        except Exception as exc:  # noqa: BLE001 - redact provider errors
            self.error = (
                safe(str(exc))[:300]
                if type(exc) is ValueError
                else "Không hoàn tất. Kiểm tra dữ liệu, cấu hình và quyền truy cập."
            )
        finally:
            self.task = None
