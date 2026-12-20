from PySide6.QtWidgets import QPlainTextEdit

from core import agent
from database import repository as repo
from models.records import MODELS
from services import desktop
from services.desktop import session
from services.export_service import label
from services.quality import check
from ui.widgets import Grid, box, combo, display, edit, text
from utils.id_generator import allocate


def records(w, l, data, opts, q, i):
    from ui.generation import generate
    from ui.widgets import yes

    table = {
        3: "requirements",
        5: "test_scenarios",
        9: "test_plans",
        10: "test_data",
    }.get(i, "test_cases")
    cases = table == "test_cases"
    uid, pid = w.uid, w.pid
    source = data[table]
    rows = source
    fields = None
    filters = []
    flags = q.get("flags") or (check(data) if cases else {})
    if cases:
        if i == 6:
            fields = [
                "test_case_id",
                "test_case_title",
                "priority",
                "review_status",
                "execution_status",
                "module",
                "test_type",
                "requirement_id",
                "scenario_id",
            ]
            filters = [
                "module",
                "priority",
                "test_type",
                "review_status",
                "execution_status",
            ]
        else:
            extras = (
                ["automation_steps", "automation_assertions"]
                if i == 7
                else ["acceptance_scenario", "acceptance_steps", "acceptance_criteria"]
            )
            fields = ["test_case_id", "test_case_title", *extras]
            rows = [r for r in source if r[extras[-1]]]
    bar = box(l, True)
    text(bar, f"{len(rows)} bản ghi", "section")
    bar.addStretch()
    if i not in (7, 8):
        w.action(bar, "Sinh bằng AI", lambda: generate(w, data, [table], opts))
    w.action(bar, "Xuất Excel", lambda: w.go(13))
    if i == 6:
        quality = combo(["Tất cả chất lượng", "Validated", "Need Review", "Invalid"])
        bar.insertWidget(1, quality)
    grid = Grid(l, rows, fields, filters)
    if i == 6:
        w.cases = grid
        if getattr(w, "trace_target", None):
            grid.query.setText(w.trace_target)
            w.trace_target = None

        def filter_quality():
            grid.source.beginResetModel()
            grid.source.rows = [
                r
                for r in source
                if not quality.currentIndex()
                or flags.get(r["test_case_id"], {}).get("status")
                == quality.currentText()
            ]
            grid.source.search = [
                " ".join(map(display, r.values())).casefold() for r in grid.source.rows
            ]
            grid.source.endResetModel()
            details.clear()
            grid.refresh()

        quality.currentIndexChanged.connect(filter_quality)
    details = QPlainTextEdit()
    details.setReadOnly(True)
    details.setMaximumHeight(190)
    l.addWidget(details)

    def show():
        if not grid.currentIndex().isValid():
            details.clear()
            return
        row = grid.selected()
        issues = flags.get(row.get("test_case_id"), {})
        header = (
            (
                "Quality · "
                + issues.get("status", "")
                + "   "
                + " · ".join(issues.get("reasons", []))
                + "\n"
            )
            if cases
            else ""
        )
        details.setPlainText(
            header
            + "\n".join(
                label(k) + "    " + display(v) for k, v in row.items() if v or v is None
            )
        )

    grid.selectionModel().currentChanged.connect(lambda *_: show())
    show()

    def save(old, new, event):
        updated = [new if x == old else x for x in source if x != old or new]
        if not old:
            updated.append(new)
        repo.save(uid, pid, data, {table: updated}, event)
        w.refresh()

    def change(create=False):
        old = None if create else grid.selected()
        model = MODELS[table]
        values = old or {
            k: ("" if f.is_required() else f.default)
            for k, f in model.model_fields.items()
        }
        locked = {next(iter(values))} if old and table != "test_plans" else set()
        if (
            table == "test_scenarios"
            and old
            and any(c["scenario_id"] == old["scenario_id"] for c in data["test_cases"])
        ):
            locked.add("requirement_id")
        if cases:
            locked.update(["test_case_id", "review_status", "approver", "module_code"])
            if old:
                locked.update(["module", "scenario_id", "requirement_id"])
            else:
                values["test_type"] = "Functional Test"
        new = edit(w, "Chi tiết • " + w.title.text(), values, table, locked)
        if new:
            if cases and not old:
                allocate([new], source)
            if (
                cases
                and old
                and any(
                    new[k] != old[k]
                    for k in [
                        "preconditions",
                        "test_steps",
                        "test_data",
                        "expected_result",
                        "test_case_title",
                    ]
                )
            ):
                new.update(review_status="Draft", approver="")
            save(old, new, "Cập nhật")

    def remove():
        row = grid.selected()
        if yes(w, "Xóa dòng đã chọn và dữ liệu liên kết?"):
            save(row, None, "Xóa")

    def decide(status):
        old = grid.selected()
        save(old, dict(old, review_status=status, approver=w.email), status)

    def regenerate():
        old = grid.selected()
        if old["review_status"] != "Draft" or old["execution_status"] != "Not Run":
            raise ValueError("Chỉ sinh lại bản nháp chưa chạy.")
        if not yes(w, "Thay bản nháp đã chọn và dữ liệu liên quan?"):
            return

        def run(report):
            with session(desktop.active(uid), report) as api:
                changes = agent.regenerate(api, data, opts, old, report)
                report("Lưu bản nháp")
                agent.save_extension(api, uid, pid, data, changes, opts, "Sinh lại")

        w.start(run, lambda _: w.refresh())

    actions = box(l, True)
    if i not in (7, 8) and (i != 9 or not rows):
        w.action(actions, "Thêm mới", lambda: change(True))
    if rows:
        grid.doubleClicked.connect(lambda _: w.guard(change))
        w.action(actions, "Chỉnh sửa", change)
        if i == 6:
            w.action(actions, "Phê duyệt", lambda: decide("Approved"), "primary")
            w.action(actions, "Từ chối", lambda: decide("Rejected"))
            w.action(actions, "Sinh lại", regenerate)
        if i not in (7, 8):
            w.action(actions, "Xóa", remove, "danger")
    actions.addStretch()
