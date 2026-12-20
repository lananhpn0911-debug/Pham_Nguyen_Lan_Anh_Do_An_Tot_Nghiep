import json
from copy import deepcopy
from datetime import date, timedelta
from unittest.mock import Mock

import pytest

from core import agent
from database import repository as repo
from database.connection import connect
from services.quality import check, duplicate, partition, timing
from utils.date_utils import calendar_context, resolve


@pytest.mark.parametrize(
    "base,end",
    [
        ("2027-01-28", "2027-02-04"),
        ("2026-12-28", "2027-01-04"),
        ("2028-02-22", "2028-02-29"),
        ("2028-02-29", "2028-03-07"),
    ],
)
def test_calendar(records, base, end):
    c = dict(
        records["test_cases"][0],
        reference_date=base,
        test_data="Hạn trả hiện tại: " + base,
        expected_result="Hạn trả mới: " + end,
    )
    assert not timing(c, "cộng 7 ngày")
    assert timing(c, "cộng 8 ngày")
    assert timing(c, "")[0].startswith("Open Point")
    assert resolve("{REF+7}", calendar_context(base)) == end


@pytest.mark.parametrize("offset,wrong", [(-1, False), (0, True), (1, True)])
def test_overdue(records, offset, wrong):
    ref = date(2028, 2, 29)
    c = dict(
        records["test_cases"][0],
        reference_date=str(ref),
        test_data=f"Hạn trả hiện tại: {ref + timedelta(days=offset)}",
        preconditions="Đã quá hạn một ngày",
    )
    assert bool(timing(c, "")) == wrong
    c.update(preconditions="Chưa quá hạn", test_case_title="Đúng ngày đến hạn")
    assert bool(timing(c, "")) == (offset != 0)


def test_gate(records):
    records["documents"] = [{"name": "srs.md", "content": "Login"}]
    c = records["test_cases"][0]
    copy = dict(c, test_case_id="MAN-LIB-0002")
    records["test_cases"].append(copy)
    original = deepcopy(records)
    official, flags = partition(records)
    assert flags[copy["test_case_id"]]["duplicate"] == "Exact Duplicate"
    assert official["test_cases"] == [c] and records == original
    assert duplicate(c, dict(copy, test_case_title="B")) == "Semantic Duplicate"
    assert duplicate(c, dict(copy, test_data="User: Example")) == "Similar but Valid"
    assert not duplicate(c, dict(copy, requirement_id="B"))
    c["expected_result"] = "Thông báo “Lỗi tự đặt”"
    assert check(records)[c["test_case_id"]]["unsupported"]
    records["documents"] = []
    assert not partition(records)[0]["test_cases"]


def test_run_metadata(project, records):
    records["test_cases"][0]["rule_ids"] = "A.BR1"
    client = Mock(model="demo", tokens=50)
    ids = set()
    for i in range(2):
        client.chat.side_effect = [json.dumps(records[t]) for t in agent.FLOW]
        agent.run(
            client,
            1,
            project,
            agent.FLOW,
            repo.read(1, project),
            lambda _: None,
            {"api_key": "hidden-value", "reference_date": "2027-01-28"},
        )
        result = repo.read(1, project)
        meta, q = repo.current_run(1, project, result)
        ids.add(meta["run_id"])
        assert meta["status"] == "completed" and meta["tokens"] == 50
        assert q["flags"]["MAN-LIB-0001"]["status"] == "Validated"
        assert "hidden-value" not in json.dumps(meta)
    assert len(ids) == 2
    with connect() as db:
        assert db.execute("SELECT count(*) FROM generation_runs").fetchone()[0] == 2
    assert repo.current_run(1, project, dict(result, test_cases=[])) == ({}, {})
