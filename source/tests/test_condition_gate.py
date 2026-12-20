import json
from io import BytesIO
from unittest.mock import Mock

from openpyxl import load_workbook

from models.records import Datum
from services.conditions import design
from services.date_fields import plan_dates
from services.export_service import workbook
from services.quality import check, timing
from services.repair import cycle


def test_conditions(records):
    item = {
        "requirement_id": "A",
        "rule_ids": ["A.BR1"],
        "test_objective": "Check price",
        "input_condition": "price < 0",
        "expected_behavior": "reject",
        "source_reference": "Login",
        "technique": "BVA",
        "scenario_type": "Boundary",
        "priority": "High",
        "partition_key": "below_min",
    }
    rows = [
        item,
        dict(item, test_objective="Reject low amount"),
        dict(item, input_condition="price < 1"),
    ]
    assert len(design(rows, records["requirements"])) == 2


def test_precise_data(records):
    values = [None, "", " ", " x", "x "]
    records["test_data"] = [
        Datum.model_validate(
            dict(records["test_data"][0], data_id=str(i), value=v)
        ).model_dump()
        for i, v in enumerate(values)
    ]
    assert [x["value"] for x in records["test_data"]] == values
    sheet = load_workbook(BytesIO(workbook(records, "test_data"))).active
    assert [r[4] for r in list(sheet.values)[1:]] == ["null", '""', " ", " x", "x "]


def test_old_calendar_errors(records):
    c = records["test_cases"][0]
    c.update(reference_date="2026-12-18", preconditions="Đã quá hạn")
    for value in ["2027-01-07", "2026-12-31", "2027-01-04"]:
        c["test_data"] = "Hạn trả hiện tại: " + value
        assert timing(c, "")
    for value in ["2026-12-17", "2026-12-11"]:
        c["test_data"] = "Hạn trả hiện tại: " + value
        assert not timing(c, "")
    c.update(
        preconditions="Chưa quá hạn",
        test_case_title="Chuyển tháng",
        test_data="current_due_date: 2027-01-07",
        expected_result="expected_new_due_date: 2027-01-14",
    )
    assert "Không chuyển tháng" in timing(c, "cộng 7 ngày")
    for k in ["year", "month"]:
        d = plan_dates(
            {
                "date_condition": k,
                "source_reference": "plus 4 days",
                "test_objective": "Extend",
                "scenario_type": "Boundary",
            },
            [],
            "2026-12-18",
        )
        assert d["extension_days"] == 4 and (
            d["expected_new_due_date"][:4] != d["current_due_date"][:4]
        ) == (k == "year")


def test_repair_preserves_status(records):
    c = records["test_cases"][0]
    c.update(execution_status="Not Run", expected_result="Hệ thống xử lý theo quy định")
    records.update(
        _options={}, documents=[{"name": "srs.md", "content": "Login"}], test_data=[]
    )
    assert check(records)[c["test_case_id"]]["unsupported"]
    client = Mock()
    empty = json.dumps({"findings": [], "gaps": []})
    client.chat.side_effect = [
        empty,
        json.dumps({c["test_case_id"]: {"expected_result": "Account list visible"}}),
        empty,
    ]
    final, q = cycle(client, records, lambda _: None)
    assert len(q["repairs"]) == 1 and final["test_cases"][0]["review_status"] == "Draft"
    assert final["test_cases"][0]["execution_status"] == "Not Run"


def test_periods_are_distinct(records):
    from services.date_fields import isolate_periods
    from services.quality import expected_date

    records["documents"] = [{"name": "srs.md", "content": "plus 7 days"}]
    records["requirements"][0]["source_reference"] = "plus 7 days"
    records["test_scenarios"][0]["scenario_name"] = "Chuyển tháng"
    c = records["test_cases"][0]
    c.update(
        reference_date="2026-12-18",
        execution_status="Not Run",
        test_data="current_due_date: 2026-12-31",
        expected_result="Thay đổi từ 2026-12-31 thành 2027-01-07",
    )
    assert expected_date(c).isoformat() == "2027-01-07"
    assert len(isolate_periods(records)) == 1
    assert expected_date(c).month == 2 and not timing(c, "plus 7 days")
    assert not isolate_periods(records)


def test_old_live_fixtures():
    from config.settings import ROOT

    data = json.loads((ROOT / "tests/fixtures/legacy.json").read_text("utf8"))
    flags = check(data)
    for prefix, i, j in [
        ("LOGIN", 5, 6),
        ("LOGIN", 8, 9),
        ("GH", 44, 45),
        ("GH", 46, 48),
        ("GH", 47, 49),
    ]:
        f = flags[f"MAN-{prefix}-{j:04}"]
        assert (
            f["duplicate"] == "Semantic Duplicate"
            and f["other"] == f"MAN-{prefix}-{i:04}"
        )
    for n in (52, 53, 76, 77, 78):
        assert flags[f"MAN-GH-{n:04}"]["date_errors"]
    for group in [
        (28, 29, 30, 31, 35, 40, 41, 42),
        (32, 33, 36, 37, 38, 56, 57, 58, 59, 60, 61, 62, 63, 64),
        (65, 66, 67, 68, 69),
    ]:
        assert any(
            flags[f"MAN-GH-{n:04}"]["duplicate"] == "Semantic Duplicate" for n in group
        )


def test_equivalent_multiple_days():
    from tests.library_evaluation import describe
    from tests.test_library_srs import sample

    c = sample()["test_cases"][9]
    assert describe(c) == describe(
        dict(c, test_data=c["test_data"].replace("13/12/2026", "11/12/2026"))
    )
    assert describe(c) != describe(
        dict(c, test_data=c["test_data"].replace("13/12/2026", "17/12/2026"))
    )


def test_two_rounds_limit(records):
    records.update(
        _options={}, documents=[{"name": "srs.md", "content": "Login"}], test_data=[]
    )
    c = records["test_cases"][0]
    c.update(execution_status="Not Run")
    client = Mock()
    cid = c["test_case_id"]
    result = json.dumps(
        {
            "findings": [],
            "gaps": [],
            "issues": [
                {"test_case_id": cid, "field": "test_case_title", "reason": "ambiguous"}
            ],
        }
    )
    client.chat.side_effect = [
        result,
        json.dumps({cid: {"test_case_title": "First revision"}}),
        result,
        json.dumps({cid: {"test_case_title": "Second revision"}}),
        result,
    ]
    final, q = cycle(client, records, lambda _: None)
    assert client.chat.call_count == 5 and q["flags"][cid]["status"] == "Need Review"
    assert final["test_cases"][0]["review_status"] == "Draft"
