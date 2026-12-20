"""Connect generation tasks to the currently selected desktop project."""

from core import agent
from database import repository as repo
from services import desktop
from services.desktop import session
from ui.widgets import yes


def generate(w, data, tasks, opts):
    uid, pid = w.uid, w.pid
    affected = set(tasks) | set(agent.DEPENDENTS.get(tasks[0], []))
    if any(data[t] for t in affected) and not yes(
        w, "Thay kết quả và xóa dữ liệu phụ thuộc sau khi sinh thành công?"
    ):
        return

    def run(report):
        with session(desktop.active(uid), report) as api:
            return agent.run(
                api, uid, pid, tasks, data, report, dict(opts, review=True)
            )

    def done(q):
        if q.get("review"):
            w.reviews[pid] = (repo.read(uid, pid), q["review"])
        error = q.get("design_errors") or any(
            i["issue_code"] == "REVIEW_INCOMPLETE"
            for flag in q.get("flags", {}).values()
            for i in flag.get("issues", [])
        )
        w.index = 12
        w.refresh(
            "Có bước thiết kế hoặc review chưa hoàn tất."
            if error
            else "Đã lưu kết quả. Xem Review Center."
        )

    w.start(run, done)
