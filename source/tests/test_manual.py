from io import BytesIO

from openpyxl import load_workbook

from services.manual_export import HEADERS, manual_workbook


def test_manual(records):
    row = records["test_cases"][0]
    row.update(
        module_code="LIB",
        actor="Bạn đọc",
        evidence="=1+1",
        test_steps=["1. Mở", "Chọn"],
    )
    records["requirements"][0]["source_document"] = "sample_srs.md"
    ws = load_workbook(BytesIO(manual_workbook(records)))["01_Manual_Test"]
    assert [c.value for c in ws[1]] == HEADERS
    assert ws["A2"].value == "MAN-LIB-0001"
    assert ws["C2"].value == "SRS"
    assert ws["I2"].value == "1. Mở\n2. Chọn"
    assert ws["Q2"].data_type == "s"
    assert ws["P2"].value == "Pass"
    for k in ("module_code", "actor", "evidence"):
        row.pop(k)
    assert manual_workbook(records)


def test_suite(records):
    from services.manual_export import UAT_HEADERS

    row = records["test_cases"][0]
    row.update(
        module_code="LIB",
        actual_result="Manual only",
        evidence="private",
        automation_steps="Seed\nCheck",
        acceptance_steps="Open\nConfirm",
        acceptance_criteria="=1+1",
        acceptance_scenario="Borrow",
    )
    book = load_workbook(BytesIO(manual_workbook(records, "=Demo", suite=True)))
    assert book.sheetnames == ["01_Manual_Test", "02_Auto_Test", "03_UAT"]
    manual, auto, uat = book.worksheets
    assert manual["P2"].value == "Pass" and manual["Q2"].value == "private"
    assert [c.value for c in auto[1]] == HEADERS
    assert [c.value for c in uat[6]] == UAT_HEADERS
    assert auto["I2"].value == "1. Seed\n2. Check"
    assert auto["P2"].value == "Not Run" and auto["Q2"].value is None
    assert uat["I7"].value == "1. Open\n2. Confirm"
    assert uat["O7"].value == "Not Decided" and uat["R7"].value == "Not Run"
    assert uat["N7"].value is None and uat["P7"].value is None
    assert uat["A1"].data_type == uat["J7"].data_type == "s"
    assert uat.freeze_panes == "C7" and uat.auto_filter.ref == "A6:S7"
    assert len(uat.data_validations.dataValidation) == 2
