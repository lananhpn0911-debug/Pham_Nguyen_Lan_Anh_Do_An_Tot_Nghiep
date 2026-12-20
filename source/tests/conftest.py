import pytest

from config import settings
from database import repository as repo
from database.connection import connect, initialize


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DB", tmp_path / "db.sqlite")
    initialize()
    with connect() as db:
        db.executemany(
            "INSERT INTO users(email,password_hash) VALUES(?,?)",
            [("a", "a"), ("b", "b")],
        )
    pid = repo.project_edit(1, "Demo", "")
    repo.upload(1, pid, [("srs.md", "Login")])
    return pid


@pytest.fixture
def records():
    from models.records import MODELS

    rows = {
        t: {k: "A" for k, v in m.model_fields.items() if v.is_required()}
        for t, m in MODELS.items()
    }
    for t in list(rows)[:3]:
        rows[t]["priority"] = "High"
    rows["requirements"].update(
        module="A", actor="User", source_reference="Login", source_document="srs.md"
    )
    rows["test_scenarios"]["scenario_type"] = "Positive"
    rows["test_cases"].update(
        test_steps=["Open form", "Enter value"],
        preconditions="User exists",
        expected_result="Account list is visible",
        test_data="User: example",
        test_type="Functional Test",
        actor="User",
        module_code="LIB",
        review_status="Draft",
        execution_status="Pass",
    )
    rows["test_cases"].update(
        actual_result="", evidence="", test_case_id="MAN-LIB-0001"
    )
    rows["test_data"]["test_case_id"] = "MAN-LIB-0001"
    rows["test_data"]["category"] = "Valid Data"
    return {k: [v] for k, v in rows.items()}
