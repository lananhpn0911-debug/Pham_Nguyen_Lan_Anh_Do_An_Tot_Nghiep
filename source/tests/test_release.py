import json
from unittest.mock import Mock, patch

import httpx
import openai
import pytest

from core import agent
from core.ai_client import AIClient
from database import repository as repo
from evaluation import run
from evaluation.metrics import independent as judge


@pytest.mark.parametrize(
    "error,expected",
    [
        (401, "API Key"),
        (404, "model"),
        (429, "quota"),
        ("timeout", "thời gian"),
        ("network", "kết nối"),
    ],
)
@patch("core.ai_client.OpenAI")
def test_provider_errors(sdk, error, expected):
    secret = "mock-only-in-memory"
    api = AIClient(secret, "https://example.org/v1", "model", 0.2, 4096, 30)
    req = httpx.Request("POST", "https://example.org/v1")
    if error == "timeout":
        exc = openai.APITimeoutError(request=req)
    elif error == "network":
        exc = openai.APIConnectionError(request=req)
    else:
        exc = openai.APIStatusError(
            secret, response=httpx.Response(error, request=req), body=None
        )
    sdk.return_value.chat.completions.create.side_effect = exc
    with pytest.raises(ValueError) as e:
        api.chat("", "Hello")
    assert expected in str(e.value) and secret not in str(e.value)


def test_no_obligation(project):
    api = Mock()
    api.chat.return_value = "[]"
    before = repo.read(1, project)
    with pytest.raises(ValueError, match="Không tìm thấy"):
        agent.run(api, 1, project, agent.FLOW, before, lambda _: None)
    assert repo.read(1, project) == before


def test_drop_during_flow(project, records):
    api = Mock()
    api.chat.side_effect = [json.dumps(records["requirements"]), ValueError("Offline")]
    before = repo.read(1, project)
    with pytest.raises(ValueError, match="Offline"):
        agent.run(api, 1, project, agent.FLOW, before, lambda _: None)
    assert before == repo.read(1, project) and api.chat.call_count == 2
    assert repo.history(1)


def test_dataset_integrity():
    for name in judge.SETS:
        catalog = judge.catalog(name)
        srs = (judge.ROOT / "datasets" / name / "SRS.md").read_text("utf8")
        assert all(row[2] in srs for row in catalog["R"].values())
        assert all(row[1] in catalog["R"] for row in catalog["B"].values())


def test_block_unapproved(tmp_path, monkeypatch):
    monkeypatch.setattr(judge, "ROOT", tmp_path)
    with pytest.raises(ValueError, match="chưa được"):
        judge.require_confirmation("demo")


def test_independent_rubric():
    rows = judge.sheets([{}, {}])
    for r in rows.values():
        r.update(
            full=["T01"],
            rules=["B01"],
            requirements=["R01"],
            unsupported=False,
            valid=True,
            evidence="mock",
        )
    rows["C002"]["duplicate_of"] = "C001"
    result = judge.score(
        rows, {"T": {"T01": [], "T02": []}, "R": {"R01": []}, "B": {"B01": []}}
    )
    assert result["T"]["rate"] == result["duplicate"]["rate"] == 0.5
    assert (
        result["accepted"]["rate"] is None and result["date_consistent"]["rate"] is None
    )


@pytest.mark.parametrize("method", ["A", "B"])
def test_isolated_experiment(method, records, tmp_path, monkeypatch):
    dataset = tmp_path / "datasets" / "demo"
    dataset.mkdir(parents=True)
    (dataset / "SRS.md").write_text("Login", "utf8")
    (dataset / "Manual Test Reference.md").write_text("forbidden-reference", "utf8")
    monkeypatch.setattr(run, "ROOT", tmp_path)
    (tmp_path / "baselines").mkdir()
    (tmp_path / "baselines" / "direct.py").write_text("fixture")
    key = "private-fixture-key"
    condition = {
        "requirement_id": "A",
        "rule_ids": ["A.BR1"],
        "test_objective": "Login",
        "input_condition": "Valid",
        "expected_behavior": "Account list",
        "technique": "EP",
        "source_reference": "Login",
        "scenario_type": "Positive",
        "priority": "High",
        "partition_key": "valid",
    }
    manual = dict(
        records["test_cases"][0], scenario_id="SC-001", test_data={"User": "example"}
    )
    inputs = []

    class Fake:
        temperature = 0.2
        max_tokens = 16384
        tokens = 0
        model = "fake"

        def __init__(self):
            self.responses = iter(
                [records["test_cases"]]
                if method == "A"
                else [records["requirements"], [condition], [manual], {"issues": []}]
            )

        def chat(self, system, content):
            inputs.append(system + content)
            self.tokens += 3
            self.on_response({"echo": key, "usage": {"total_tokens": 3}})
            return json.dumps(next(self.responses))

    out = []
    for _ in range(2):
        folder, status = run.execute(
            "demo",
            method,
            "2027-01-03",
            Fake(),
            key,
            "https://example.org/v1",
            tmp_path / "results",
            {"sha256": "fixture"},
        )
        out.append(folder)
        assert status == "completed"
        assert all(key.encode() not in p.read_bytes() for p in folder.iterdir())
        assert "forbidden-reference" not in "".join(inputs)
        rows = json.loads((folder / "processed.json").read_text("utf8"))
        assert rows[0]["execution_status"] == "Not Run"
        meta = json.loads((folder / "metadata.json").read_text("utf8"))
        assert meta["tokens"] == meta["api_calls"] * 3 and not meta["cache"]
    assert out[0] != out[1]
