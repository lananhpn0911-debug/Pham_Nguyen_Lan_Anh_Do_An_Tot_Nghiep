from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

Priority = Literal["High", "Medium", "Low"]
Kind = Literal["Positive", "Negative", "Boundary", "Business Rule"]


class Record(BaseModel):
    model_config = ConfigDict(
        str_strip_whitespace=True, str_min_length=1, extra="forbid"
    )


class Requirement(Record):
    requirement_id: str
    requirement_name: str
    description: str
    requirement_type: str
    business_rules: str
    acceptance_criteria: str
    priority: Priority
    source_document: str
    source_reference: str
    module: str = Field(default="", min_length=0)
    actor: str = Field(default="", min_length=0)
    parent_id: str = Field(default="", min_length=0)
    open_point: str = Field(default="", min_length=0)
    clarification: str = Field(default="", min_length=0)
    conditions: str = Field(default="", min_length=0)


class Scenario(Record):
    scenario_id: str
    requirement_id: str
    module: str
    scenario_name: str
    description: str
    priority: Priority
    scenario_type: Kind
    technique: str = Field(default="", min_length=0)
    condition: str = Field(default="", min_length=0)


class Case(Record):
    test_case_id: str
    requirement_id: str
    scenario_id: str
    module: str
    test_case_title: str
    preconditions: str
    test_steps: list[str] = Field(min_length=1)
    test_data: Annotated[str, StringConstraints(strip_whitespace=False)]
    expected_result: str
    priority: Priority
    test_type: str
    review_status: Literal["Draft", "Approved", "Rejected"] = "Draft"
    execution_status: Literal["Not Run", "Pass", "Fail", "Blocked"] = "Not Run"
    actual_result: str = Field(default="", min_length=0)
    rule_ids: str = Field(default="", min_length=0)
    reference_date: str = Field(default="", min_length=0)
    automation_assertions: str = Field(default="", min_length=0)
    approver: str = Field(default="", min_length=0)
    notes: str = Field(default="", min_length=0)
    actor: str = Field(default="", min_length=0)
    module_code: str = Field(default="", min_length=0)
    evidence: str = Field(default="", min_length=0)

    automation_steps: str = Field(default="", min_length=0)
    acceptance_scenario: str = Field(default="", min_length=0)
    acceptance_steps: str = Field(default="", min_length=0)
    acceptance_criteria: str = Field(default="", min_length=0)
    open_point: str = Field(default="", min_length=0)


class Plan(Record):
    introduction: str
    test_objectives: str
    in_scope: str
    out_of_scope: str
    test_strategy: str
    test_types: str
    test_environment: str
    entry_criteria: str
    exit_criteria: str
    risks: str
    assumptions: str
    open_points: str = Field(default="", min_length=0)


class Datum(Record):
    data_id: str
    test_case_id: str
    category: Literal[
        "Valid Data",
        "Invalid Data",
        "Boundary Data",
        "Empty Data",
        "Special Characters",
        "Date and Time Data",
    ]
    field_name: str
    value: (
        Annotated[str, StringConstraints(strip_whitespace=False, min_length=0)] | None
    )
    expected_result: str


MODELS = {
    "requirements": Requirement,
    "test_scenarios": Scenario,
    "test_cases": Case,
    "test_plans": Plan,
    "test_data": Datum,
}
LABELS = dict(
    zip(
        MODELS,
        ["Requirements", "Test Scenarios", "Test Cases", "Test Plan", "Test Data"],
    )
)
PARENT = {
    "test_scenarios": "requirements",
    "test_cases": "test_scenarios",
    "test_data": "test_cases",
}


def identity(table: str, row: dict) -> str:
    return (
        "plan" if table == "test_plans" else row[next(iter(MODELS[table].model_fields))]
    )
