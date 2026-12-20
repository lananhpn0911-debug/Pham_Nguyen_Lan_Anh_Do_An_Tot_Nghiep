from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QFileDialog,
    QMessageBox,
    QPlainTextEdit,
    QProgressBar,
)

from core import agent
from database import repository as repo
from models.records import MODELS
from services import desktop
from services.coverage_service import audit
from services.desktop import session
from services.export_service import OPTIONS, matrix
from services.generation import selected_stages
from services.review_service import review
from services.rule_checks import rules
from ui.generation import generate
from ui.options import preferences, settings
from ui.records import records
from ui.widgets import Grid, box, combo, edit, text, yes


def project_edit(w, p=None):
    values = edit(
        w,
        "Thông tin dự án",
        {"Tên": p["name"] if p else "", "Mô tả": p["description"] if p else ""},
    )
    if values:
        w.pid = repo.project_edit(w.uid, *values.values(), p["id"] if p else None)
        w.refresh()


def stats(layout, items):
    row = box(layout, True)
    for k, v in items.items():
        card = box(row, False, "panel", 12, 3)
        text(card, k, "muted")
        text(card, v, "number")


def projects(w, l, dash):
    def total(k):
        return sum(p[k] for p in w.items)

    if dash:
        stats(
            l,
            {
                "Dự án": len(w.items),
                "Requirements": total("reqs"),
                "Scenarios": total("scenarios"),
                "Test Cases": total("cases"),
                "Chờ review": total("cases") - total("reviewed"),
                "Đã review": total("reviewed"),
            },
        )
    bar = box(l, True)
    text(bar, "Dự án gần đây" if dash else "Danh sách dự án", "section")
    bar.addStretch()
    w.action(bar, "＋  Tạo dự án", lambda: project_edit(w), "primary")
    row = box(l, True)
    l.setStretchFactor(row.parentWidget(), 1)
    left = box(row)
    rows = [
        {
            "Tên": p["name"],
            "Tài liệu": p["docs"],
            "Test Cases": p["cases"],
            "Cập nhật UTC": p["updated"],
            "Ngày tạo UTC": p["created"],
            "Mô tả": p["description"],
            "ID": p["id"],
        }
        for p in w.items
    ]
    grid = Grid(
        left,
        rows[:5] if dash else rows,
        ["Tên", "Tài liệu", "Test Cases", "Cập nhật UTC"]
        if dash
        else list(rows[0])
        if rows
        else None,
        () if dash or not rows else ("Tài liệu",),
        not dash,
    )

    def current():
        return next(p for p in w.items if p["id"] == grid.selected()["ID"])

    def open_project():
        w.projects.setCurrentIndex(w.projects.findData(current()["id"]))
        w.go(2)

    def delete():
        p = current()
        if yes(w, "Xóa toàn bộ dữ liệu của " + p["name"] + "?"):
            repo.project_edit(w.uid, p["name"], "", p["id"], True)
            w.pending.pop(p["id"], None)
            w.reviews.pop(p["id"], None)
            w.refresh("Đã xóa.")

    if rows:
        actions = box(left, True)
        w.action(actions, "Mở dự án", open_project)
        grid.doubleClicked.connect(lambda _: w.guard(open_project))
        if not dash:
            w.action(actions, "Chi tiết và đổi tên", lambda: project_edit(w, current()))
            w.action(actions, "Xóa", delete, "danger")
        actions.addStretch()
    else:
        text(left, "Bắt đầu bằng cách tạo một dự án.", "muted")
    if dash:
        chart = box(row, False, "panel", 16, 6)
        row.setStretch(0, 2)
        row.setStretch(1, 1)
        text(chart, "Phân loại Test Case", "section")
        for k, n in repo.distribution(w.uid).items():
            text(chart, f"{k}   ·   {n}", "muted")
            b = QProgressBar()
            b.setTextVisible(False)
            b.setRange(0, total("cases"))
            b.setValue(n)
            chart.addWidget(b)
        if not total("cases"):
            text(chart, "Chưa có Test Case.", "muted")
        chart.addStretch()
        text(l, "Hoạt động gần đây", "section")
        Grid(l, repo.history(w.uid, 6), search=False)


def documents(w, l, data):
    pid = w.pid
    bar = box(l, True)
    text(bar, "01   Tài liệu nguồn", "section")
    bar.addStretch()

    def read():
        paths = QFileDialog.getOpenFileNames(
            w, "Chọn SRS hoặc BRD", "", "Tài liệu (*.pdf *.docx *.txt *.md)"
        )[0]
        if paths:

            def ready(result):
                w.pending[pid] = result
                w.go(2)

            w.start(lambda report: desktop.parse_files(paths, report), ready)

    w.action(bar, "Chọn tài liệu", read, "primary")
    pending = w.pending.get(pid, [])

    def save():
        repo.upload(w.uid, pid, [(n, t) for n, t, _ in pending])
        w.pending.pop(pid)
        w.refresh()

    if pending:
        w.action(bar, "Lưu tài liệu", save)
    docs = [
        {
            "Tên": n,
            "Loại": Path(n).suffix,
            "Kích thước": f"{size:,} B",
            "Trạng thái": "Chờ lưu",
            "text": t,
        }
        for n, t, size in pending
    ]
    docs.extend(
        {
            "Tên": d["name"],
            "Loại": Path(d["name"]).suffix,
            "Kích thước": f"{len(d['content']):,} ký tự",
            "Trạng thái": "Đã lưu",
            "text": d["content"],
        }
        for d in data["documents"]
    )
    row = box(l, True)
    l.setStretchFactor(row.parentWidget(), 1)
    grid = Grid(row, docs, ["Tên", "Loại", "Kích thước", "Trạng thái"], search=False)
    preview = QPlainTextEdit()
    preview.setReadOnly(True)
    preview.setPlaceholderText(
        "Xem trước SRS  ·  PDF, DOCX, TXT, MD   /   10 MB mỗi tệp"
    )
    row.addWidget(preview, 1)
    if docs:

        def show():
            preview.setPlainText(grid.selected()["text"][:100000])

        grid.selectionModel().currentRowChanged.connect(lambda *_: show())
        show()
    text(l, "02   Cấu hình sinh", "section")
    save_opts = preferences(w, l)
    text(
        l,
        "AI sẽ nhận toàn bộ tài liệu đã lưu. Kiểm tra nội dung nhạy cảm trước khi chạy.",
        "warning",
    )
    actions = box(l, True)

    def launch():
        opts = save_opts()
        generate(w, data, selected_stages("requirements", True, opts["outputs"]), opts)

    w.action(actions, "03   Chạy AI Agent", launch, "primary").setEnabled(
        bool(data["documents"]) and not pending
    )
    w.action(
        actions,
        "Chỉ phân tích Requirements",
        lambda: generate(w, data, ["requirements"], save_opts()),
    ).setEnabled(bool(data["documents"]) and not pending)
    w.action(actions, "Review", lambda: w.go(12))
    w.action(actions, "Xuất Excel", lambda: w.go(13))


def reviews(w, l, data, opts, q):
    uid, pid = w.uid, w.pid
    checks = audit(dict(data, _quality=q))
    stats(
        l,
        {
            title: f"{checks[k]} / {checks['total']}"
            for title, k in [
                ("Đã liên kết", "linked"),
                ("Validated", "validated"),
                ("Approved", "approved"),
            ]
        },
    )
    cached = w.reviews.get(pid)
    result = cached[1] if cached and cached[0] == data else q.get("review") or {}
    rows = [
        {"ID": r[0], "Nội dung": " · ".join(r[1:])}
        for r in checks["points"] + checks["issues"]
    ]
    rows.extend(
        {"ID": k, "Nội dung": v} for k, v in checks["unvalidated_rules"].items()
    )
    rows.extend(
        {"ID": k, "Nội dung": "Chưa có Test Case hợp lệ"}
        for k in checks["validated_missing"]
    )
    rows.extend(
        {"ID": k, "Nội dung": " · ".join(flag["reasons"])}
        for k, flag in q.get("flags", {}).items()
        if flag.get("reasons")
    )
    rows.extend(
        {
            "ID": r.get("test_case_id", "Đề xuất"),
            "Nội dung": str(r.get("test_case_title", "")),
        }
        for r in q.get("suggested", [])
    )
    rows.extend({"ID": "AI Review", "Nội dung": x} for x in result.get("findings", []))
    Grid(l, rows)
    bar = box(l, True)

    def ready(value):
        w.reviews[pid] = (data, value)
        w.go(12)

    def run(report):
        with session(desktop.active(uid), report) as api:
            report("AI Review")
            return review(api, data, opts)

    w.action(bar, "AI Review", lambda: w.start(run, ready), "primary").setEnabled(
        bool(data["test_cases"])
    )
    w.action(bar, "Duyệt Manual Test", lambda: w.go(6))
    gaps = result.get("gaps", [])
    if gaps:
        pick = combo([g["condition"] for g in gaps])
        pick.setMaximumWidth(360)
        bar.addWidget(pick)

        def supplement():
            gap = gaps[pick.currentIndex()]

            def work(report):
                with session(desktop.active(uid), report) as api:
                    updates = agent.supplement(api, data, opts, [gap], report)
                    report("Coverage Recovery")
                    if updates:
                        agent.save_extension(
                            api, uid, pid, data, updates, opts, "Sinh bổ sung"
                        )
                    return bool(updates)

            w.start(
                work, lambda ok: w.refresh("Đã bổ sung." if ok else "Không có ca mới.")
            )

        w.action(bar, "Sinh bổ sung", supplement)


def exports(w, l, data, opts):
    text(l, "Chọn định dạng Excel", "section")
    formats = ["Full Project", "Test Suite", *OPTIONS[:7], "All Drafts", "Needs Review"]
    pick = combo([x.replace("Automation Test", "Automation Design") for x in formats])
    l.addWidget(pick)
    desc = text(l, "", "muted")

    def update():
        name = formats[pick.currentIndex()]
        count = (
            9
            if name == "Full Project"
            else 3
            if name in ("Test Suite", "All Drafts", "Needs Review")
            else 1
        )
        desc.setText(
            f"{name}.xlsx    /    {count} sheet   ·   Dữ liệu nguồn trước khi lọc"
        )

    pick.currentIndexChanged.connect(update)
    update()
    stats(
        l,
        {
            k: len(data[t])
            for t, k in zip(
                MODELS,
                ["Requirements", "Scenarios", "Manual", "Test Plan", "Test Data"],
            )
        },
    )
    project = w.project["name"]

    def save():
        name = formats[pick.currentIndex()]
        path = QFileDialog.getSaveFileName(
            w, "Lưu Excel", name + ".xlsx", "Excel (*.xlsx)"
        )[0]
        if path:
            dest = Path(path)
            if dest.suffix.lower() != ".xlsx":
                raise ValueError("Tên file cần có đuôi .xlsx")

            def ready(file):
                dialog = QMessageBox(w)
                dialog.setWindowTitle("Đã xuất Excel")
                dialog.setText(str(file))
                for title, target in [("Mở file", file), ("Mở thư mục", file.parent)]:
                    dialog.addButton(title, QMessageBox.ActionRole).clicked.connect(
                        lambda _, p=target: QDesktopServices.openUrl(
                            QUrl.fromLocalFile(str(p))
                        )
                    )
                dialog.addButton(QMessageBox.Close)
                dialog.exec()
                dialog.deleteLater()

            w.start(
                lambda report: desktop.export(
                    dest, data, name, project, opts["reference_date"], report
                ),
                ready,
            )

    w.action(l, "Xuất Excel…", save, "primary")
    l.addStretch()


def render(w, l, i):
    if i in (0, 1):
        return projects(w, l, i == 0)
    if i == 14:
        return Grid(l, repo.history(w.uid))
    if i == 15:
        return settings(w, l)
    data = repo.read(w.uid, w.pid)
    if i == 2:
        return documents(w, l, data)
    if i == 4:
        return Grid(
            l,
            [
                {"Requirement": r["requirement_id"], "Rule ID": k, "Nội dung": v}
                for r in data["requirements"]
                for k, v in rules(r).items()
            ],
        )
    if i == 11:
        rows = matrix(data)
        mapped = len({r for r, s, c in rows if c})
        stats(
            l,
            {
                "Có Test Case": mapped,
                "Chưa có Test Case": len(data["requirements"]) - mapped,
            },
        )
        text(
            l,
            "Liên kết trực tiếp trong dự án. Không đo độ bao phủ nghiệp vụ thực nghiệm.",
            "muted",
        )
        grid = Grid(
            l,
            [
                dict(zip(["Requirement", "Scenario", "Manual Test"], row))
                for row in rows
            ],
        )

        def jump():
            target = grid.selected()["Manual Test"]
            if target:
                w.trace_target = target
                w.go(6)

        w.action(l, "Mở Manual Test", jump)
        return
    opts = repo.preferences(w.uid, w.pid)
    meta, q = (
        repo.current_run(w.uid, w.pid, data) if i in (6, 7, 8, 12, 13) else ({}, {})
    )
    if i in (6, 7, 8, 12) and len(data["test_cases"]) >= 30 and not q.get("flags"):
        from services.quality import check

        def compute(report):
            report("Quality Validation")
            flags = check(data)
            report("Đã kiểm tra chất lượng")
            return flags

        def ready(flags):
            quality = dict(q, flags=flags)
            if i == 12:
                reviews(w, l, data, opts, quality)
            else:
                records(w, l, data, opts, quality, i)

        w.start(compute, ready)
        return
    if i == 12:
        return reviews(w, l, data, opts, q)
    if i == 13:
        return exports(w, l, dict(data, _run=meta, _quality=q), opts)
    records(w, l, data, opts, q, i)
