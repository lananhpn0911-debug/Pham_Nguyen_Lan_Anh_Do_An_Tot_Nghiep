import json
from unittest.mock import Mock

import pytest

from core import agent
from database import repository as repo


def test_workflow(project, records):
    api = Mock()
    for stages in (agent.FLOW, ["test_plans"], ["test_data"], agent.FLOW):
        api.chat.side_effect = ["bad"] + [json.dumps(records[x]) for x in stages]
        agent.run(api, 1, project, stages, repo.read(1, project), lambda x: None)
        data = repo.read(1, project)
        assert len(data["test_cases"]) == 1
        assert data["test_cases"][0]["execution_status"] == "Not Run"
        assert data[stages[-1]]
    assert not data["test_data"]
    with pytest.raises(ValueError):
        repo.read(2, project)
    repo.save(1, project, data, {"requirements": []}, "delete")
    assert not repo.read(1, project)["test_cases"]


def test_rollback(project, records):
    api = Mock()
    api.chat.side_effect = [json.dumps(records["requirements"]), "oops", "oops", "oops"]
    data = repo.read(1, project)
    with pytest.raises(ValueError):
        agent.run(api, 1, project, agent.FLOW, data, lambda x: None)
    assert api.chat.call_count == 4
    assert data == repo.read(1, project)


def test_module_code_across_batches(records):
    api = Mock()
    records["test_scenarios"] = [
        dict(records["test_scenarios"][0], scenario_id=str(i)) for i in range(3)
    ]
    rows = [
        dict(
            records["test_cases"][0],
            scenario_id=str(i),
            test_case_id=f"TC{i}",
            test_data=f"Input: {i}",
            module_code=code,
        )
        for i, code in enumerate(["LIB", "LIB", "LIBR"])
    ]
    api.chat.side_effect = [json.dumps(rows[:2]), json.dumps(rows[2:])]
    result = agent.stage(api, "test_cases", records, lambda x: None)
    assert len(result) == 3
    assert {x["module_code"] for x in result} == {"LIB"}
