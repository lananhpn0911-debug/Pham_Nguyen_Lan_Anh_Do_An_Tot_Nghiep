"""Structured, evidence-backed calendar planning. No business-specific durations."""

import re
from datetime import date, timedelta

from utils.date_utils import calendar_context, increment


def plan_dates(condition, sources, reference):
    ctx = calendar_context(reference)
    ref = date.fromisoformat(ctx["Reference Test Date"])
    kind = condition["date_condition"]
    days = increment(condition["source_reference"])
    if days is None:
        days = increment("\n".join(sources))
    if days is not None and days > (date.max - ref).days - 732:
        days = None
    due = None
    if kind == "before":
        due = ref + timedelta(days=1)
    if kind == "overdue":
        due = ref - timedelta(days=1)
    if kind == "overdue_many":
        due = ref - timedelta(days=3)
    if kind == "leap":
        due = date.fromisoformat(ctx["anchors"]["LEAP_DAY"])
    if kind in ("month", "year") and days and days <= 366:
        for offset in range(732):
            candidate = ref + timedelta(days=offset + 1)
            end = candidate + timedelta(days=days)
            if (
                kind == "month"
                and end.year == candidate.year
                and end.month != candidate.month
            ) or (kind == "year" and end.year > candidate.year):
                due = candidate
                break
    new = (
        due + timedelta(days=days)
        if due
        and days
        and kind in ("month", "year", "leap", "before")
        and condition["scenario_type"] != "Negative"
        else None
    )
    return {
        "test_objective": condition["test_objective"],
        "reference_date": ref.isoformat(),
        "current_due_date": due and due.isoformat(),
        "extension_days": days,
        "expected_new_due_date": new and new.isoformat(),
        "date_condition": kind,
    }


def isolate_periods(data):
    """Separate a synthetic month boundary from an overlapping year boundary.
    Preserve dates from evidence and never edit human decisions or unrelated fields.
    """
    from services.quality import due, evidence, expected_date

    docs = {d["name"]: d["content"] for d in data.get("documents", [])}
    req = {r["requirement_id"]: r for r in data["requirements"]}
    scenarios = {s["scenario_id"]: s for s in data["test_scenarios"]}
    log = []
    for c in data["test_cases"]:
        if (
            c.get("review_status") != "Draft"
            or c.get("execution_status") != "Not Run"
            or c.get("actual_result")
            or c.get("evidence")
        ):
            continue
        s = scenarios.get(c["scenario_id"])
        r = req.get(c["requirement_id"])
        if not s or not evidence(r, docs) or s["requirement_id"] != r["requirement_id"]:
            continue
        goal = s["scenario_name"].lower()
        if not re.search(
            r"cuối tháng|chuyển tháng|qua tháng|month.boundary|end.of.month", goal
        ) or re.search(r"năm|year", goal):
            continue
        if sum(x["scenario_id"] == s["scenario_id"] for x in data["test_cases"]) != 1:
            continue
        start = due(c)
        end = expected_date(c)
        days = increment(r["source_reference"])
        if (
            not start
            or not end
            or not days
            or (end - start).days != days
            or start.year == end.year
        ):
            continue
        if start.isoformat() == c["reference_date"] or any(
            v.isoformat() in docs[r["source_document"]] for v in (start, end)
        ):
            continue
        plan = plan_dates(
            {
                "test_objective": goal,
                "date_condition": "month",
                "source_reference": r["source_reference"],
                "scenario_type": s["scenario_type"],
            },
            [],
            c["reference_date"],
        )
        if not plan["expected_new_due_date"]:
            continue
        replacements = {
            start.isoformat(): plan["current_due_date"],
            end.isoformat(): plan["expected_new_due_date"],
        }
        pattern = re.compile("|".join(replacements))

        def substitute(value, mapping=replacements, regex=pattern):
            if isinstance(value, str):
                return regex.sub(lambda m: mapping[m[0]], value)
            return value

        if not all(
            k in c["test_data"] + " " + c["expected_result"] for k in replacements
        ):
            continue
        for row in [
            c,
            s,
            *[x for x in data["test_data"] if x["test_case_id"] == c["test_case_id"]],
        ]:
            for key, val in row.items():
                if key.endswith("_id") or key in {
                    "rule_ids",
                    "reference_date",
                    "notes",
                    "source_reference",
                }:
                    continue
                row[key] = (
                    [substitute(x) for x in val]
                    if isinstance(val, list)
                    else substitute(val)
                )
        for condition in data.get("_conditions", []):
            if (
                condition["requirement_id"] == c["requirement_id"]
                and condition["test_objective"].lower() == goal
            ):
                for k in ["input_condition", "expected_behavior", "test_objective"]:
                    condition[k] = substitute(condition[k])
        log.append({"id": c["test_case_id"], "replacements": replacements})
    return log
