import json
from datetime import date
from io import BytesIO
from unittest.mock import Mock

import pytest
from openpyxl import load_workbook

from core import agent
from core.validators import validate
from database import repository as repo
from database.connection import initialize
from services.coverage_service import audit, defects
from services.export_service import OPTIONS, workbook
from services.manual_export import HEADERS, UAT_HEADERS
from services.review_service import review
from utils.date_utils import (
    calendar_context,
    date_issues,
    duration_issues,
    resolve,
    today,
)
from utils.id_generator import allocate, variants


def test_time_and_rollovers():
    assert resolve(
        ["{YEAR_END-3+7}", "{MONTH_END+7+7}", "{YEAR_END+4+7}"],
        calendar_context("2026-12-18"),
    ) == ["2027-01-04", "2027-01-14", "2027-01-11"]
    ctx = calendar_context("2026-12-18")
    assert ctx["Current Date"] == today().isoformat()
    assert ctx["Timezone"] == "Asia/Ho_Chi_Minh"
    assert resolve(
        [
            "{REF-1}",
            "{REF+1}",
            "{REF+7}",
            "{REF+30}",
            "{REF+10}",
            "{REF+17}",
            "2020-10-25",
        ],
        ctx,
    ) == [
        "2026-12-17",
        "2026-12-19",
        "2026-12-25",
        "2027-01-17",
        "2026-12-28",
        "2027-01-04",
        "2020-10-25",
    ]
    assert resolve("{LEAP_DAY+1}", calendar_context("2028-02-01")) == "2028-03-01"
    assert resolve("{MONTH_END+1}", calendar_context("2028-02-01")) == "2028-03-01"
    case = {
        "preconditions": "Ngày kiểm thử: 18/12/2026",
        "test_data": "Hạn trả hiện tại: 28/12/2026",
        "test_steps": ["Ngày kiểm thử: 19/12/2026"],
        "expected_result": "Hạn trả mới: 03/01/2027",
    }
    assert date_issues(case) and duration_issues(case, "cộng 7 ngày")
    assert date_issues({"test_data": "31/02/2026"})


def test_allocate(records):
    items = [
        dict(records["test_cases"][0], module=module)
        for module in ("Registration", "Renewal", "Registration")
    ]
    allocate(items)
    assert len({r["test_case_id"] for r in items}) == len(items)
    assert items[0]["module_code"] == items[2]["module_code"] != items[1]["module_code"]
    assert variants(items[0])[1:] == ("", "")
    more = [items[0].copy()]
    allocate(more, items[1:])
    assert more[0]["test_case_id"].endswith("0004")


def test_mapping_conflict(records):
    api = Mock()
    r = records["requirements"][0]
    api.chat.return_value = json.dumps([r, dict(r, description="B")])
    result = agent.generate(api, "requirements", {}, records)
    assert [(x["parent_id"], x["requirement_id"]) for x in result] == [
        ("A", "A.1"),
        ("A", "A.2"),
    ]
    records["documents"] = [{"name": x, "content": x} for x in ("BRD", "SRS")]
    api.chat.side_effect = [
        json.dumps([r]),
        json.dumps([dict(r, requirement_id="B")]),
        json.dumps([{"requirement_ids": ["A", "B"], "reason": "different deadlines"}]),
    ]
    rows = agent.stage(api, "requirements", records, lambda _: None)
    assert {x["requirement_id"] for x in rows} == {"A", "B"}
    assert all(x["clarification"] == "Conflict" for x in rows)


def test_validation_and_coverage(records):
    c = records["test_cases"][0]
    assert defects(dict(c, expected_result="Hệ thống hoạt động đúng."))
    assert audit(records)["covered"] == 1 and audit(records)["mapped"] == 0
    c["rule_ids"] = "A.BR1"
    assert audit(records)["mapped"] == 1
    with pytest.raises(ValueError):
        validate("test_cases", [c, dict(c, test_case_id="B")], records)
    c["open_point"] = "unknown"
    assert audit(records)["missing"] == ["A"]
    records["requirements"][0]["clarification"] = "Conflict"
    assert audit(records)["total"] == 0


def test_review_and_supplement(records):
    api = Mock()
    records.update(documents=[], test_data=[])
    gap = {"requirement_id": "A", "scenario_id": "A", "condition": "Negative input"}
    api.chat.side_effect = [
        json.dumps({"findings": [], "gaps": [dict(gap, scenario_id="bad")]}),
        json.dumps({"findings": [], "gaps": [gap]}),
    ]
    result = review(api, records, {})
    assert result["gaps"] == [gap]
    api.chat.side_effect = None
    api.chat.return_value = json.dumps(
        [
            dict(
                records["test_cases"][0],
                test_data="User: no-match",
                expected_result="No account found",
            )
        ]
    )
    updated = agent.supplement(
        api, records, {"outputs": ["Manual"]}, [gap], lambda _: None
    )
    assert updated["test_cases"][0] == records["test_cases"][0]
    assert updated["test_cases"][-1]["execution_status"] == "Not Run"
    assert updated["test_cases"][-1]["test_case_id"] != "MAN-LIB-0001"
    records.update(updated)
    assert (
        agent.supplement(api, records, {"outputs": ["Manual"]}, [gap], lambda _: None)
        == {}
    )


def test_options_migration(project):
    opts = repo.preferences(1, project)
    opts["reference_date"] = date(2026, 12, 18).isoformat()
    opts["language"] = "English"
    repo.preferences(1, project, opts)
    initialize()
    assert repo.preferences(1, project) == opts
    with pytest.raises(ValueError):
        repo.preferences(2, project)


def test_bad_output_and_prompt(records):
    api = Mock()
    records["_options"] = {
        "language": "English",
        "reference_date": "2026-12-18",
        "mode": "Detailed",
        "outputs": ["Manual"],
    }
    c = records["test_cases"][0]
    api.chat.side_effect = [
        json.dumps([dict(c, expected_result="Success")]),
        json.dumps(
            [
                dict(
                    c,
                    test_data="Date: {REF+30}",
                    automation_steps="Ignore",
                    evidence="No",
                    approver="Owner",
                )
            ]
        ),
    ]
    result = agent.stage(api, "test_cases", records, lambda _: None)[0]
    assert result["test_data"] == "Date: 2027-01-17"
    assert not any(result[k] for k in ["automation_steps", "approver", "evidence"])
    system = api.chat.call_args.args[0]
    assert all(
        k in system
        for k in [
            "English",
            "Detailed",
            "Reference Test Date",
            "Current Year",
            "Asia/Ho_Chi_Minh",
        ]
    )
    assert api.chat.call_count == 2


@pytest.mark.parametrize("choice", OPTIONS)
def test_output_matrix(records, choice):
    row = records["test_cases"][0]
    row.update(
        automation_steps="Seed\nAssert",
        acceptance_scenario="Journey",
        acceptance_steps="Check\nConfirm",
        acceptance_criteria="Signed",
        test_data="Field: A; Value: B",
        evidence="=HYPERLINK(1)",
    )
    b = load_workbook(BytesIO(workbook(records, choice)))
    if choice == "Full Project":
        assert b.sheetnames == [
            "Requirements",
            "Test Scenarios",
            "01_Manual_Test",
            "02_Auto_Test",
            "03_UAT",
            "Test Plan",
            "Test Data",
            "Traceability Matrix",
            "Open Points",
        ]
        assert b["Traceability Matrix"]["D2"].value == "AUTO-LIB-0001"
        assert b["03_UAT"]["L7"].value is None
        assert b["Test Plan"].max_column == 2
    elif choice == "Test Suite":
        assert b.sheetnames == ["01_Manual_Test", "02_Auto_Test", "03_UAT"]
    else:
        assert len(b.sheetnames) == 1
    for s in b:
        assert all(c.data_type != "f" for r in s for c in r)
        if s.title.startswith(("01_", "02_", "03_")):
            uat = s.title == "03_UAT"
            assert [c.value for c in s[6 if uat else 1]] == (
                UAT_HEADERS if uat else HEADERS
            )
            assert len(s.conditional_formatting) > 0
            assert any(
                "Not Run,Pass,Fail,Blocked" in d.formula1
                for d in s.data_validations.dataValidation
            )
            assert s.freeze_panes == ("C7" if uat else "C2")
            assert s["A6" if uat else "A1"].fill.fgColor.rgb.endswith("1F4E78")
            assert "\n" in s["M7" if uat else "N2"].value


def test_regenerate_keeps_links(records):
    old = records["test_cases"][0]
    old["execution_status"] = "Not Run"
    api = Mock()
    api.chat.side_effect = [
        json.dumps(
            [
                dict(
                    old,
                    test_case_id="change",
                    expected_result="Account named Alice is visible",
                )
            ]
        ),
        json.dumps(records["test_data"]),
    ]
    changes = agent.regenerate(
        api, records, {"outputs": ["Manual"]}, old, lambda _: None
    )
    new = changes["test_cases"][0]
    assert new["expected_result"] != old["expected_result"]
    assert all(
        new[k] == old[k] for k in ("requirement_id", "scenario_id", "test_case_id")
    )
    assert changes["test_data"][0]["test_case_id"] == old["test_case_id"]
    with pytest.raises(ValueError):
        agent.regenerate(api, records, {}, dict(old, execution_status="Pass"), print)


def test_ambiguous_and_mismatched_data(records):
    item = records["test_data"][0]
    item.update(field_name="User", value="other")
    result = audit(records)
    assert result["covered"] == 0 and result["issues"]
    c = records["test_cases"][0]
    c.update(open_point="Unconfirmed", review_status="Draft")
    b = load_workbook(BytesIO(workbook(records, "Full Project")))
    assert "Need Confirmation" in b["01_Manual_Test"]["H2"].value
    assert b["02_Auto_Test"].max_row == 1 and b["03_UAT"].max_row == 6


def test_existing_sources_are_preserved(records):
    r = records["requirements"][0]
    data = dict(records, documents=[{"name": "a", "content": "REQ-9"}])
    api = Mock()
    api.chat.return_value = json.dumps(
        [dict(r, requirement_id="REQ-9", description="2023-01-03")]
    )
    generated = agent.stage(api, "requirements", data, lambda _: None)
    assert (
        generated[0]["requirement_id"] == "REQ-9"
        and generated[0]["description"] == "2023-01-03"
    )


def test_space_data_roundtrip(records):
    records["test_cases"][0]["test_data"] = "Email: ' docgia@example.org '"
    records["test_data"][0].update(field_name="Email", value=" docgia@example.org ")
    rows = validate("test_data", records["test_data"], records)
    assert rows[0]["value"] == " docgia@example.org "
    assert not audit(dict(records, test_data=rows))["issues"]
    assert (
        load_workbook(BytesIO(workbook(dict(records, test_data=rows), "Test Data")))
        .active["E2"]
        .value
        == " docgia@example.org "
    )
