"""Compact generation for the condition-based workflow."""

import json
import re
import time
from contextlib import contextmanager

from models.records import Case, Datum
from services.date_fields import plan_dates
from services.grounding import recover
from services.issues import merge, normalized
from services.quality import check
from services.review_service import request, review
from services.rule_checks import rules
from utils.date_utils import calendar_context, resolve
from utils.id_generator import allocate

STAGES = (
    "Requirement Analysis",
    "Test Condition Design",
    "Scenario Generation",
    "Manual Generation",
    "Review",
    "Repair",
    "Auto Generation",
    "UAT Generation",
    "Test Data Generation",
    "Test Plan",
    "Python Validation",
)


class Meter:
    def __init__(self, client, report):
        self.client = client
        self.report = report
        self.stats = {
            name: {"calls": 0, "tokens": 0, "seconds": 0.0} for name in STAGES
        }
        self.step = None

    @contextmanager
    def stage(self, name):
        self.report(name)
        last = self.step
        self.step = name
        started = time.monotonic()
        try:
            yield
        finally:
            self.stats[name]["seconds"] += time.monotonic() - started
            self.step = last

    def chat(self, *args):
        s = self.stats[self.step]
        s["calls"] += 1
        before = getattr(self.client, "tokens", None)
        try:
            return self.client.chat(*args)
        finally:
            after = getattr(self.client, "tokens", None)
            if isinstance(after, int) and s["tokens"] is not None:
                s["tokens"] += after - (before or 0)
            else:
                s["tokens"] = None


def serialize(values):
    if not isinstance(values, dict) or not values:
        raise ValueError("Supply field values")
    return "\n".join(
        f"{k}: {json.dumps(v, ensure_ascii=False) if v is None or isinstance(v, str) and (not v or v != v.strip() or v == 'null' or chr(10) in v) else v}"
        for k, v in values.items()
    )


def data_rows(cases):
    result = []
    for c in cases:
        for line in c["test_data"].splitlines():
            k, sep, value = line.partition(":")
            if not sep:
                k, value = "input", line
            else:
                value = value.removeprefix(" ")
            if value == "null" or value.startswith('"') and value.endswith('"'):
                try:
                    value = json.loads(value)
                except ValueError:
                    pass
            category = (
                "Empty Data"
                if value is None or value == ""
                else "Date and Time Data"
                if re.fullmatch(r"\d{4}-\d\d-\d\d", value)
                else "Boundary Data"
                if c["test_type"] == "Boundary Test"
                else "Invalid Data"
                if c["test_type"] == "Negative Test"
                else "Valid Data"
            )
            result.append(
                Datum(
                    data_id=f"TD-{len(result) + 1:04}",
                    test_case_id=c["test_case_id"],
                    field_name=k or "input",
                    value=value,
                    category=category,
                    expected_result=c["expected_result"],
                ).model_dump()
            )
    return result


def manual(client, data):
    from core.stages import batches

    opts = data["_options"]
    req = {r["requirement_id"]: r for r in data["requirements"]}
    ctx = calendar_context(opts.get("reference_date"))
    result = []
    conditions = data["_conditions"]
    indexed = {
        (
            x["requirement_id"],
            resolve(x["test_objective"], ctx),
            resolve(x["input_condition"], ctx),
            resolve(x["expected_behavior"], ctx),
        ): x
        for x in conditions
    }
    for group in batches(data["test_scenarios"], 7):
        sources = {
            k: r["source_reference"]
            for k, r in req.items()
            if any(s["module"] == r["module"] for s in group)
        }
        links = {}
        payload = []
        for s in group:
            sid = s["scenario_id"]
            r = req[s["requirement_id"]]
            item = indexed.get(
                (
                    s["requirement_id"],
                    s["scenario_name"],
                    s["condition"],
                    s["description"],
                )
            )
            links[sid] = (s, r, item)
            p = {
                k: s[k]
                for k in (
                    "scenario_id",
                    "requirement_id",
                    "scenario_name",
                    "condition",
                    "description",
                )
            }
            if item and item["date_condition"] != "none":
                p["date_fields"] = plan_dates(
                    item,
                    [v for k, v in sources.items() if req[k]["module"] == s["module"]],
                    opts["reference_date"],
                )
            payload.append(p)

        def parse(rows, lookup=links):
            if (
                not isinstance(rows, list)
                or len(rows) != len(lookup)
                or {x["scenario_id"] for x in rows} != lookup.keys()
            ):
                raise ValueError("Missing scenario")
            generated = []
            for x in rows:
                s, r, item = lookup[x["scenario_id"]]
                values = (
                    resolve(serialize(x["test_data"]), ctx)
                    if isinstance(x["test_data"], dict)
                    else resolve(x["test_data"], ctx)
                )
                generated.append(
                    Case(
                        test_case_id="pending",
                        scenario_id=s["scenario_id"],
                        requirement_id=s["requirement_id"],
                        module=s["module"],
                        actor=r["actor"],
                        rule_ids=", ".join(item["rule_ids"] if item else []),
                        priority=s["priority"],
                        test_type={
                            "Positive": "Functional Test",
                            "Negative": "Negative Test",
                            "Boundary": "Boundary Test",
                            "Business Rule": "Business Rule Test",
                        }[s["scenario_type"]],
                        test_data=values,
                        reference_date=ctx["Reference Test Date"],
                        open_point=x.get("open_point") or "",
                        **{
                            k: resolve(x[k], ctx)
                            for k in (
                                "test_case_title",
                                "preconditions",
                                "expected_result",
                                "test_steps",
                            )
                        },
                    ).model_dump()
                )
            return generated

        result.extend(
            request(
                client,
                "manual_compact",
                {"sources": sources, "scenarios": payload},
                opts,
                parse,
            )
        )
    allocate(result)
    return result


def designs(client, data, task, flags):
    from core.stages import batches

    fields = (
        ("automation_steps", "automation_assertions")
        if task == "auto"
        else ("acceptance_scenario", "acceptance_steps", "acceptance_criteria")
    )
    cases = [
        c
        for c in data["test_cases"]
        if flags[c["test_case_id"]]["status"] == "Validated"
        and (
            task == "auto"
            or c["test_type"]
            not in {"Boundary Test", "Negative Test", "UI Test", "Integration Test"}
        )
    ]
    for group in batches(cases, 12):
        by_id = {c["test_case_id"]: c for c in group}

        def parse(value, allowed=by_id):
            if not isinstance(value, dict) or value.keys() - allowed.keys():
                raise ValueError("Unknown design")
            parsed = {
                k: {f: v[f] for f in fields}
                for k, v in value.items()
                if isinstance(v, dict)
                and all(isinstance(v.get(f), str) and v[f].strip() for f in fields)
            }

            if len(parsed) != len(value):
                raise ValueError("Incomplete design")
            return parsed

        payload = {
            k: [c["test_case_title"], c["test_data"], c["expected_result"]]
            for k, c in by_id.items()
        }
        for k, values in request(
            client, task, payload, data["_options"], parse
        ).items():
            by_id[k].update(values)


def reviewed(meter, data, with_data):
    from services.repair import EDITABLE

    opts = data["_options"]
    with meter.stage("Python Validation"):
        meter.report("Coverage Recovery")
        q = recover(data)
        if with_data:
            data["test_data"] = data_rows(data["test_cases"])
    log = []
    active = list(data["test_cases"])
    notes = []
    gaps = []
    for turn in range(3):
        if not active:
            break
        if opts.get("review", True):
            with meter.stage("Review"):
                try:
                    report = review(meter, dict(data, test_cases=active), opts)
                except ValueError:
                    from services.issues import local

                    report = {
                        "issues": [
                            local(
                                x["test_case_id"],
                                "review",
                                "REVIEW_INCOMPLETE",
                                "ERROR",
                                "Review chưa hoàn tất",
                            )
                            for x in active
                        ],
                        "gaps": [],
                    }
            ids = {c["test_case_id"] for c in active}
            notes = [x for x in notes if x["test_case_id"] not in ids] + report[
                "issues"
            ]
            gaps = report["gaps"]
        flags = merge(check(data), notes)
        if turn == 0:
            q["first_review_flags"] = flags
        if turn == 2:
            break
        todo = {}
        for c in active:
            k = c["test_case_id"]
            for issue in flags[k]["issues"]:
                field = issue["field"]
                if (
                    not issue["blocking"]
                    or field not in EDITABLE
                    or issue["issue_code"] in {"UNSUPPORTED_CORE", "EXACT_DUPLICATE"}
                ):
                    continue
                todo.setdefault(k, {})[field] = issue["description"]
        if not todo:
            break
        rows = {c["test_case_id"]: c for c in active}
        req = {r["requirement_id"]: r for r in data["requirements"]}
        payload = []
        for k, errors in todo.items():
            c = rows[k]
            r = req[c["requirement_id"]]
            payload.append(
                {
                    "test_case_id": k,
                    "errors": errors,
                    "source": r["source_reference"],
                    "rules": rules(r),
                    "case": {
                        key: c[key]
                        for key in set(errors)
                        | {
                            "test_case_title",
                            "test_data",
                            "expected_result",
                            "test_steps",
                            "preconditions",
                        }
                    },
                }
            )

        def parse(patches, allowed=todo, current=rows, parents=req):
            if not isinstance(patches, dict) or patches.keys() - allowed.keys():
                raise ValueError("Wrong target")
            updates = {}
            for k, values in patches.items():
                if not isinstance(values, dict) or values.keys() - allowed[k].keys():
                    raise ValueError("Wrong field")
                new = Case.model_validate({**current[k], **values}).model_dump()
                from utils.date_utils import date_issues

                if set(date_issues(new)) - set(date_issues(current[k])):
                    raise ValueError("Repair introduced invalid dates")
                if (
                    "rule_ids" in values
                    and {v.strip() for v in values["rule_ids"].split(",") if v.strip()}
                    - rules(parents[new["requirement_id"]]).keys()
                ):
                    raise ValueError("Repair introduced an unknown rule")
                if new != current[k]:
                    updates[k] = new
            return updates

        with meter.stage("Repair"):
            try:
                updates = request(meter, "repair", payload, opts, parse)
            except ValueError:
                updates = {}
        log.append({"targets": todo, "changed": list(updates)})
        active = []
        for k, new in updates.items():
            rows[k].update(new)
            active.append(rows[k])
        if active:
            with meter.stage("Python Validation"):
                changes = recover(data)
                q["calendar_changes"].extend(changes["calendar_changes"])
                q["local"].extend(changes["local"])
                if with_data:
                    data["test_data"] = data_rows(data["test_cases"])
    final = merge(check(data), notes)
    q.update(
        flags=final,
        repairs=log,
        conditions=data["_conditions"],
        review={
            "issues": normalized(notes),
            "gaps": gaps,
            "findings": [f"{x['test_case_id']} · {x['description']}" for x in notes],
        },
        suggested=[],
    )
    q["recovered"] = [
        k
        for k, v in q["initial_flags"].items()
        if (
            v["status"] != "Validated"
            or q.get("first_review_flags", {}).get(k, v)["status"] != "Validated"
        )
        and final[k]["status"] == "Validated"
    ]
    for output, task in [("Automation", "auto"), ("UAT", "uat")]:
        if output in opts["outputs"]:
            with meter.stage(output.replace("Automation", "Auto") + " Generation"):
                try:
                    designs(meter, data, task, final)
                except ValueError as exc:
                    q.setdefault("design_errors", []).append(task + " · " + str(exc))
    if with_data:
        with meter.stage("Test Data Generation"):
            data["test_data"] = data_rows(data["test_cases"])
    return q
