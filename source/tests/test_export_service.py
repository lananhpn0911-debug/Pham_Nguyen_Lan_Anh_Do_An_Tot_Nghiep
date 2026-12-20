from io import BytesIO

from openpyxl import load_workbook

from services.export_service import workbook


def test_workbook(records):
    records["requirements"][0]["description"] = "=1+1"
    book = load_workbook(BytesIO(workbook(records)))
    assert len(book.sheetnames) == 6
    assert book["Requirements"]["C2"].data_type == "s"
    assert (
        book["Traceability Matrix"]["C2"].value
        == records["test_cases"][0]["test_case_id"]
    )
    assert all(s.freeze_panes == "A2" and s.auto_filter.ref for s in book)
