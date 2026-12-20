import json
from unittest.mock import Mock, patch

import pytest

from core.agent import generate
from core.ai_client import AIClient
from database import repository as repo
from database.connection import connect, initialize
from services.conditions import design
from services.document_service import extract
from services.quality import check, duplicate
from services.review_service import request


def test_empty_retry(records):
    client = Mock()
    client.chat.side_effect = ["[]", json.dumps(records["requirements"])]
    assert generate(client, "requirements", {}, records)
    assert client.chat.call_count == 2


def test_rule_map(records):
    row = {
        "requirement_id": "A",
        "rule_ids": ["br1"],
        "test_objective": "Save",
        "input_condition": "Ready",
        "expected_behavior": "Ready to saved",
        "technique": "State",
        "source_reference": "Login",
        "scenario_type": "Positive",
        "priority": "Medium",
        "partition_key": "ready",
    }
    result = design(
        [row, row, dict(row, expected_behavior="Ready to queued")],
        records["requirements"],
    )
    assert len(result) == 2 and result[0]["rule_ids"] == ["A.BR1"]
    with pytest.raises(ValueError, match="rule_map"):
        design([dict(row, rule_ids=["Z.BR1"])], records["requirements"])


def test_prerequisite(records):
    records["requirements"][0]["conditions"] = "Active account required"
    c = records["test_cases"][0]
    c["preconditions"] = "N/A"
    assert any(
        issue["issue_code"] == "MISSING_PRECONDITION"
        for issue in check(records)[c["test_case_id"]]["issues"]
    )


def test_boundary(records):
    a = dict(
        records["test_cases"][0], test_type="Boundary Test", test_data="value: 1000"
    )
    assert duplicate(a, dict(a, test_data="value: 1001")) == "Similar but Valid"


def test_repair_reference():
    api = Mock()
    api.chat.return_value = json.dumps({"x": {"test_steps": ["{REF+1}"]}})
    out = request(api, "repair", [], {"reference_date": "2028-02-28"}, lambda x: x)
    assert out["x"]["test_steps"] == ["2028-02-29"]
    assert "Asia/Ho_Chi_Minh" in api.chat.call_args.args[0]


@patch("core.ai_client.OpenAI")
def test_no_send(sdk):
    api = AIClient("fake", "https://example.org", "mock", 0.2, 600, 10)
    with pytest.raises(ValueError, match="thông tin"):
        api.chat("", "Authorization: Bearer " + "x" * 27)
    sdk.return_value.chat.completions.create.assert_not_called()


@pytest.mark.parametrize("name", ["../x.md", "C:\\x.txt", "x:y.md"])
def test_path(name):
    with pytest.raises(ValueError):
        extract(name, b"test")


def test_project_lifecycle(project):
    pid = repo.project_edit(1, "x' OR 1=1 --", "sample")
    repo.project_edit(2, "denied", "", pid, True)
    assert not repo.projects(2)
    assert len(repo.projects(1)) == 2
    repo.project_edit(1, "renamed", "", pid)
    assert any(p["name"] == "renamed" for p in repo.projects(1))
    initialize()
    repo.project_edit(1, "renamed", "", pid, True)
    assert len(repo.projects(1)) == 1
    with connect() as db:
        assert not db.execute("PRAGMA foreign_key_check").fetchall()


def test_selection():
    from services.generation import selected_stages

    assert selected_stages("requirements", True, ["Test Plan"]) == [
        "requirements",
        "test_plans",
    ]
    assert selected_stages("requirements", True, ["Test Data"]) == [
        "requirements",
        "test_scenarios",
        "test_cases",
        "test_data",
    ]
    with pytest.raises(ValueError):
        selected_stages("requirements", True, [])


def test_empty_rollback_with_data(project, records):
    from core.agent import FLOW, run

    repo.save(1, project, repo.read(1, project), records, "fixture")
    before = repo.read(1, project)
    api = Mock()
    api.chat.return_value = "[]"
    with pytest.raises(ValueError):
        run(api, 1, project, FLOW, before, lambda _: None)
    assert api.chat.call_count == 2 and repo.read(1, project) == before
