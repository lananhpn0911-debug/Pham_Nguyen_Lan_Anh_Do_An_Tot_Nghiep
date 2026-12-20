"""Plan partitions before rendering scenarios. No fixture values in the objective key."""

import re
from typing import Literal

from models.records import Kind, Priority, Record
from services.quality import clean
from services.rule_checks import rules


class Condition(Record):
    requirement_id: str
    rule_ids: list[str]
    test_objective: str
    input_condition: str
    expected_behavior: str
    technique: str
    source_reference: str
    scenario_type: Kind
    priority: Priority
    partition_key: str
    date_condition: Literal[
        "none", "before", "overdue", "overdue_many", "month", "year", "leap", "on_due"
    ] = "none"


def key(c):
    return (
        c.requirement_id,
        tuple(sorted(c.rule_ids)),
        c.scenario_type,
        c.date_condition,
        clean(c.expected_behavior),
        clean(c.test_objective) if c.scenario_type != "Boundary" else "",
        clean(c.input_condition)
        if c.scenario_type != "Boundary"
        else re.sub(r"\s+", "", clean(c.input_condition)),
        re.sub(r"\W+", "_", clean(c.partition_key)),
        tuple(re.findall(r"(?<![a-zA-Z])(?:[<>]=?|=)?\d+\b", c.input_condition))
        if c.scenario_type == "Boundary"
        else (),
    )


def design(rows, parents):
    lookup = {r["requirement_id"]: r for r in parents}
    result = []
    seen = set()
    for row in rows:
        item = Condition.model_validate(row)
        r = lookup.get(item.requirement_id)
        if not r or not clean(item.source_reference) in clean(r["source_reference"]):
            raise ValueError("Copy source_reference from the linked requirement")
        allowed = rules(r)
        aliases = {k.casefold(): k for k in allowed}
        aliases.update({k.rsplit(".", 1)[-1].casefold(): k for k in allowed})
        item.rule_ids = list(
            dict.fromkeys(aliases.get(k.casefold(), k) for k in item.rule_ids)
        )
        if set(item.rule_ids) - allowed.keys() or (allowed and not item.rule_ids):
            raise ValueError(
                f"Invalid rule_map for {item.requirement_id}. Copy applicable IDs only from {list(allowed)}. Use [] only if no rules."
            )
        signature = key(item)
        if signature in seen:
            continue
        seen.add(signature)
        result.append(item.model_dump())
    return result


def scenarios(items, parents):
    modules = {r["requirement_id"]: r["module"] for r in parents}
    return [
        {
            "scenario_id": f"SC-{i:03d}",
            "module": modules[c["requirement_id"]],
            "requirement_id": c["requirement_id"],
            "scenario_name": c["test_objective"],
            "description": c["expected_behavior"],
            "condition": c["input_condition"],
            "scenario_type": c["scenario_type"],
            "priority": c["priority"],
            "technique": c["technique"],
        }
        for i, c in enumerate(items, 1)
    ]
