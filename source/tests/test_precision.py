import json
from unittest.mock import Mock

import pytest

from config.settings import ROOT
from core import agent
from database import repository as repo
from services.compact import Meter, data_rows, reviewed
from services.coverage_service import audit
from services.export_service import matrix
from services.grounding import recover
from services.issues import BLOCKING, DETAIL, OPTIONAL, merge, normalized, point_kind
from services.quality import check


@pytest.fixture
def historical():
    return json.loads((ROOT / "tests/fixtures/standard.json").read_text("utf8"))


def test_four_false_positives(historical):
    recover(historical)
    flags = check(historical)
    for n in range(3, 7):
        k = f"MAN-DN-{n:04d}"
        assert flags[k]["status"] == "Validated" and flags[k]["point_type"] == DETAIL
        c = historical["test_cases"][n - 1]
        assert "phiên đăng nhập" not in c["expected_result"]
        assert ("Thông tin đăng nhập không đúng" if n == 3 else "không được gửi") in c[
            "expected_result"
        ]
    assert flags["MAN-GH-0009"]["status"] != "Validated"


def test_cross_links(historical):
    recover(historical)
    case = historical["test_cases"][6]
    assert "Gia hạn sách.2.BR1" in case["rule_ids"]
    assert {r[0] for r in matrix(historical, True) if r[2] == case["test_case_id"]} == {
        "Gia hạn sách.1",
        "Gia hạn sách.2",
    }
    assert not any("Sai mã" in v for _, v in audit(historical)["issues"])


@pytest.mark.parametrize(
    "message,kind",
    [
        ("SRS không nêu tên button", DETAIL),
        ("Không nêu nội dung thông báo", DETAIL),
        ("Không rõ đúng ngày đến hạn có được phép", BLOCKING),
        ("Optional improvement", OPTIONAL),
    ],
)
def test_questions(message, kind):
    assert point_kind(message) == kind


def test_dedupe_and_scope():
    i = {
        "test_case_id": "A",
        "field": "priority",
        "issue_code": "NAMING",
        "severity": "ERROR",
        "description": "A and B",
        "blocking": True,
    }
    result = normalized(
        [i, i, dict(i, issue_code="CORRECT"), dict(i, field="automation_assertions")]
    )
    assert len(result) == 1 and not result[0]["blocking"]
    flags = {k: {"status": "Validated", "issues": []} for k in ["A", "B"]}
    merge(flags, [dict(i, field="test_steps", issue_code="MISSING_STEP")])
    assert flags["A"]["status"] == "Need Review" and flags["B"]["status"] == "Validated"


def ready(records):
    c = records["test_cases"][0]
    c.update(
        rule_ids="A.BR1",
        execution_status="Not Run",
        automation_assertions="",
        automation_steps="",
    )
    records.update(
        _options={"outputs": ["Manual"]},
        _conditions=[],
        documents=[{"name": "srs.md", "content": "Login"}],
        test_data=[],
    )
    return c


def test_no_auto_dependency(records):
    c = ready(records)
    c.update(open_point="SRS không mô tả locator")
    assert check(records)[c["test_case_id"]]["status"] == "Validated"


def test_recovery_and_clear(records):
    c = ready(records)
    c["rule_ids"] = ""
    q = recover(records)
    assert q["recovered"] == [c["test_case_id"]]
    assert check(records)[c["test_case_id"]]["issues"] == []


def test_delta_review(records):
    c = ready(records)
    records["test_cases"].append(
        dict(
            c,
            test_case_id="MAN-LIB-0002",
            test_data="User: other",
            test_case_title="Other",
        )
    )
    fake = Mock(tokens=0)
    issue = {
        "test_case_id": c["test_case_id"],
        "field": "preconditions",
        "issue_code": "MISSING_INPUT",
        "severity": "ERROR",
        "description": "Missing input",
        "source_reference": "Login",
        "suggested_fix": "Clarify",
        "blocking": True,
    }
    fake.chat.side_effect = [
        json.dumps({"issues": [issue]}),
        json.dumps({c["test_case_id"]: {"preconditions": "Active account exists"}}),
        '{"issues":[]}',
    ]
    q = reviewed(Meter(fake, lambda _: None), records, False)
    assert (
        c["preconditions"] == "Active account exists"
        and not q["flags"][c["test_case_id"]]["issues"]
    )
    assert "MAN-LIB-0002" not in fake.chat.call_args.args[1]
    assert c["review_status"] == "Draft" and c["execution_status"] == "Not Run"


def test_cache_scope(project, records):
    api = Mock(model="test", tokens=0)
    api.chat.return_value = json.dumps(records["requirements"])
    for mode in ("Standard", "Standard", "Essential"):
        agent.run(
            api,
            1,
            project,
            ["requirements"],
            repo.read(1, project),
            lambda _: None,
            {"mode": mode},
        )
    assert api.chat.call_count == 2


def test_lossless_fields(records):
    c = ready(records)
    c["test_data"] = 'a: null\nb: ""\nc: " "\nd: " a"\ne: "a "'
    assert [x["value"] for x in data_rows([c])] == [None, "", " ", " a", "a "]


def test_calendar_false_positive(records):
    from services.quality import timing

    c = ready(records)
    c.update(
        reference_date="2026-12-18",
        test_data="current_due_date: 2026-12-17",
        expected_result="Từ chối. Hạn trả giữ nguyên 2026-12-17.",
    )
    datum = {"field_name": "expected_new_due_date", "value": None}
    assert not timing(c, "plus 7 days", [datum])
    assert timing(c, "plus 7 days", [dict(datum, value="2026-12-24")])


def test_recover_synthetic_date_only(records):
    from services.grounding import repair_calendar_inputs

    c = ready(records)
    records["documents"][0]["content"] = "plus 3 days"
    records["requirements"][0]["source_reference"] = "plus 3 days"
    c.update(
        reference_date="2026-12-18",
        preconditions="Chưa quá hạn",
        test_data="current_due_date: 2026-12-18",
        expected_result="Hạn mới 2026-12-21",
        test_case_title="Đúng ngày đến hạn",
    )
    assert not repair_calendar_inputs(records)
    c.update(test_case_title="Regular positive")
    assert repair_calendar_inputs(records)
    assert "2026-12-19" in c["test_data"] and "2026-12-22" in c["expected_result"]


def test_views_keep_drafts(records):
    from services.export_service import subset

    c = ready(records)
    records["test_cases"].append(
        dict(c, test_case_id="MAN-T-0002", open_point="Unknown business rule")
    )
    assert len(subset(records, "draft")["test_cases"]) == 2
    assert len(subset(records, "validated")["test_cases"]) == 1
    assert len(subset(records, "review")["test_cases"]) == 1
    assert len(records["test_cases"]) == 2
