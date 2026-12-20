"""Manual, automation and acceptance test exports. Preserve source requirement IDs."""

import re
import textwrap
from copy import copy
from functools import lru_cache
from io import BytesIO

from openpyxl import Workbook, load_workbook
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.worksheet.datavalidation import DataValidation

from config.settings import ROOT
from utils.id_generator import display_cases, variants

HEADERS = [
    "TC ID",
    "Requirement ID",
    "Source",
    "Module",
    "Function/Group",
    "Actor",
    "Test Scenario",
    "Preconditions",
    "Test Steps",
    "Expected Result",
    "Test Type",
    "Priority",
    "Source/Screen Reference",
    "Test Data",
    "Actual Result",
    "Status",
    "Evidence",
]
WIDTHS = [21, 20, 13, 13, 24, 17, 34, 40, 58, 49, 23, 14, 37, 35, 35, 16, 26]


UAT_HEADERS = [
    "UAT ID",
    "Requirement ID",
    "Source",
    "Module",
    "Business Process",
    "Actor / Business User",
    "Acceptance Scenario",
    "Preconditions",
    "User Acceptance Steps",
    "Acceptance Criteria",
    "Priority",
    "Business Owner / Approver",
    "Test Data",
    "Actual Result",
    "UAT Decision",
    "Evidence",
    "Defect ID",
    "Status",
    "Open Point / Note",
]
UAT_WIDTHS = [
    21,
    20,
    13,
    13,
    24,
    22,
    38,
    40,
    54,
    48,
    14,
    26,
    34,
    30,
    24,
    22,
    17,
    16,
    35,
]


def _steps(lines):
    if isinstance(lines, str):
        lines = lines.splitlines()
    return "\n".join(
        f"{i}. " + re.sub(r"^\s*(?:\d+[.)]|[-•])\s+", "", step.strip())
        for i, step in enumerate((s for s in lines if s.strip()), 1)
    )


@lru_cache(maxsize=3)
def template(name):
    if name not in ("01_Manual_Test", "02_Auto_Test", "03_UAT"):
        return None
    file = "01_Manual_Test.xlsx" if name == "01_Manual_Test" else "TestGen-Suite.xlsx"
    path = ROOT / "samples/templates" / file
    if not path.exists():
        return None
    return load_workbook(path, data_only=True)[name]


def safe(value):
    text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", str(value))
    return re.sub(
        r"(?i)(?:sk-[\w-]{12,}|(?:api[_ -]?key|authorization)\s*[:=]\s*(?:bearer\s+)?\S+)",
        "[REDACTED]",
        text,
    )


def _sheet(ws, headers, widths, rows, top=1):
    ref = template(ws.title)
    if ref is not None:
        widths = [ref.column_dimensions[c.column_letter].width for c in ref[top]]
        ws.freeze_panes = ref.freeze_panes
    else:
        ws.freeze_panes = f"A{top + 1}"
    line = Side(style="thin", color="303030")
    for i, values in enumerate([headers, *rows], top):
        height = 1
        for j, (text, width) in enumerate(zip(values, widths, strict=True), 1):
            text = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f]", "", text)
            text = safe(text)
            if re.search(
                r"\{(?:REF|MONTH_END|NEXT_MONTH_END|YEAR_END|LEAP_DAY)[^}]*\}", text
            ):
                raise ValueError("Còn biểu thức ngày chưa giải quyết trong Excel.")
            if len(text) > 32767:
                raise ValueError("Nội dung vượt giới hạn ký tự của Excel.")
            cell = ws.cell(i, j)
            cell.value = text
            cell.data_type = "s"
            cell.font = Font(
                name="Calibri",
                size=11,
                bold=i == top,
                color="FFFFFF" if i == top else "111111",
            )
            cell.border = Border(left=line, right=line, top=line, bottom=line)
            cell.alignment = Alignment(
                horizontal="center" if i == top else "left",
                vertical="bottom" if i == top else "top",
                wrap_text=True,
            )
            if i == top:
                ws.column_dimensions[cell.column_letter].width = width
                cell.fill = PatternFill("solid", fgColor="1F4E78")
            if ref is not None:
                source = ref.cell(top if i == top else top + 1, j)
                for attr in ("font", "border", "alignment", "fill"):
                    setattr(cell, attr, copy(getattr(source, attr)))
            height = max(
                height,
                sum(
                    max(1, len(textwrap.wrap(part, int(width * 0.83))))
                    for part in text.splitlines()
                ),
            )
        ws.row_dimensions[i].height = 32 if i == top else min(409, 16 * height + 10)

    ws.auto_filter.ref = f"A{top}:{ws.cell(ws.max_row, len(headers)).coordinate}"


def _dropdown(ws, col, start, choices):
    rule = DataValidation(type="list", formula1=f'"{choices}"', showErrorMessage=True)
    ws.add_data_validation(rule)
    address = f"{col}{start}:{col}{max(start, ws.max_row)}"
    rule.add(address)
    for state, color in zip(
        choices.split(","), ["F1F5F9", "DCFCE7", "FEE2E2", "FEF3C7"]
    ):
        ws.conditional_formatting.add(
            address,
            CellIsRule(
                operator="equal",
                formula=[f'"{state}"'],
                fill=PatternFill("solid", fgColor=color),
            ),
        )


def _intro(ws, project):
    for i, (label, body) in enumerate(
        [
            (
                "Mục đích",
                "Nghiệm thu các quy trình nghiệp vụ theo yêu cầu và tiêu chí chấp nhận đã thống nhất.",
            ),
            (
                "Nguyên tắc",
                "Đại diện nghiệp vụ thực hiện trên môi trường UAT, ghi kết quả, quyết định và bằng chứng cho từng ca.",
            ),
            (
                "Lưu ý",
                "Xác nhận các điểm còn mở trước khi nghiệm thu. Ghi mã lỗi nếu kết quả thực tế khác kỳ vọng.",
            ),
        ],
        2,
    ):
        ws.merge_cells(f"B{i}:S{i}")
        ws.cell(i, 1, label).font = Font(name="Calibri", bold=True, color="1F4E78")
        ws.cell(i, 1).fill = PatternFill("solid", fgColor="DDEBF7")
        ws.cell(i, 2, body).font = Font(name="Calibri", size=11)
        ws.row_dimensions[i].height = 21
    ws.merge_cells("A1:S1")
    title = ws["A1"]
    title.value = safe(project) + " – USER ACCEPTANCE TEST (UAT)"
    title.data_type = "s"
    title.fill = PatternFill("solid", fgColor="1F4E78")
    title.font = Font(name="Calibri", bold=True, color="FFFFFF", size=14)
    ws.row_dimensions[1].height = 26


def manual_workbook(data: dict, project: str = "TestGen AI", *, suite=False) -> bytes:
    """Keep execution results isolated across the three test methods."""
    book = Workbook()
    ws = book.active
    ws.title = "01_Manual_Test"
    reqs = {r["requirement_id"]: r for r in data["requirements"]}
    manual, auto, uat = [], [], []
    for c in display_cases(data["test_cases"]):
        man_id, auto_id, uat_id = variants(c)
        rid = c["requirement_id"]
        req = reqs[rid]
        doc = req["source_document"]
        match = re.search(r"(?<![A-Z])(BRD|SRS|FRD|PRD)(?![A-Z])", doc.upper())
        code = man_id.split("-")[1]
        fields = re.sub(r";\s*(?=[^;\n:]{1,45}:)", "\n", c["test_data"])
        shared = [
            rid,
            match[1] if match else doc,
            code,
            c["module"],
            c.get("actor") or req.get("actor") or "Need Confirmation",
        ]
        title = c["test_case_title"]
        subject = re.sub(r"^kiểm tra\s*:?\s*", "", title, flags=re.IGNORECASE) or title
        pre = c["preconditions"]
        if c.get("open_point") and c.get("review_status") != "Approved":
            pre = "Need Confirmation — " + c["open_point"] + "\n" + pre
        expected = c["expected_result"]
        reference = doc + "\n" + req["source_reference"]
        steps = _steps(c["test_steps"])
        manual.append(
            [
                man_id,
                *shared,
                title,
                pre,
                steps,
                expected,
                c["test_type"],
                c["priority"],
                reference,
                fields,
                c.get("actual_result", ""),
                c.get("execution_status", "Not Run"),
                c.get("evidence", ""),
            ]
        )
        if not suite:
            continue
        if auto_id:
            auto.append(
                [
                    auto_id,
                    *shared,
                    "Automation – " + subject,
                    pre,
                    _steps(c["automation_steps"]),
                    c.get("automation_assertions") or expected,
                    "UI/API Automation",
                    c["priority"],
                    reference,
                    fields,
                    "",
                    "Not Run",
                    "",
                ]
            )
        if uat_id:
            uat.append(
                [
                    uat_id,
                    *shared,
                    c["acceptance_scenario"],
                    pre,
                    _steps(c["acceptance_steps"]),
                    c["acceptance_criteria"],
                    c["priority"],
                    c.get("approver", ""),
                    fields,
                    "",
                    "Not Decided",
                    "",
                    "",
                    "Not Run",
                    c.get("open_point", ""),
                ]
            )
    _sheet(ws, HEADERS, WIDTHS, manual)
    statuses = "Not Run,Pass,Fail,Blocked"
    _dropdown(ws, "P", 2, statuses)
    if suite:
        automation = book.create_sheet("02_Auto_Test")
        _sheet(automation, HEADERS, WIDTHS, auto)
        _dropdown(automation, "P", 2, statuses)
        acceptance = book.create_sheet("03_UAT")
        _intro(acceptance, project)
        _sheet(acceptance, UAT_HEADERS, UAT_WIDTHS, uat, 6)
        _dropdown(acceptance, "O", 7, "Not Decided,Accept,Reject,Conditional Accept")
        _dropdown(acceptance, "R", 7, statuses)
    buf = BytesIO()
    if data.get("_run"):
        book.properties.identifier = data["_run"]["run_id"]
    book.save(buf)
    return buf.getvalue()
