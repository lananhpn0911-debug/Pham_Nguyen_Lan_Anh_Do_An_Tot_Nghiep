"""Review generated drafts only. Preserve identifiers, evidence and user state."""

from models.records import Case
from services.quality import check, partition
from services.review_service import request, review
from services.rule_checks import rules

EDITABLE = {
    "test_case_title",
    "test_steps",
    "test_data",
    "preconditions",
    "expected_result",
    "rule_ids",
    "open_point",
    "automation_steps",
    "automation_assertions",
    "acceptance_steps",
    "acceptance_scenario",
    "acceptance_criteria",
    "test_type",
}


def targets(data, report):
    rows = {
        c["test_case_id"]: c
        for c in data["test_cases"]
        if c["review_status"] == "Draft"
        and c["execution_status"] == "Not Run"
        and not c["evidence"]
        and not c["actual_result"]
    }
    errors = {}

    def add(k, field, reason):
        if k in rows and field in EDITABLE:
            errors.setdefault(k, {})[field] = reason

    for issue in report.get("issues", []):
        if issue["blocking"]:
            add(issue["test_case_id"], issue["field"], issue["description"])
    for k, v in check(data).items():
        for message in v["reasons"]:
            if message in v["date_errors"] or "đến hạn" in message:
                for field in (
                    "test_data",
                    "preconditions",
                    "test_steps",
                    "expected_result",
                ):
                    add(k, field, message)
            elif "Rule ID" in message and data.get("_conditions"):
                add(k, "rule_ids", message)
            elif "kết quả" in message or "Thông báo" in message:
                add(k, "expected_result", message)
            elif k in rows and rows[k].get("open_point") == message:
                add(k, "open_point", message)
    return errors


def cycle(client, data, report):
    opts = data["_options"]
    log = []
    from services.date_fields import isolate_periods

    adjusted = isolate_periods(data)
    original = {x["test_case_id"]: x.copy() for x in data["test_cases"]}
    first = check(data)
    try:
        result = review(client, data, opts)
    except ValueError as exc:
        findings = [
            c["test_case_id"] + " · Review chưa hoàn tất" for c in data["test_cases"]
        ]
        final, flags = partition(data, findings)
        return final, {
            "conditions": data.get("_conditions", []),
            "calendar_changes": adjusted,
            "flags": flags,
            "initial_flags": first,
            "repairs": [],
            "review": {"findings": [str(exc), *findings], "gaps": []},
            "suggested": [
                c for c in data["test_cases"] if c not in final["test_cases"]
            ],
            "review_incomplete": True,
        }
    initial = result
    failed = set()
    for turn in (1, 2):
        todo = targets(data, result)
        if not todo:
            break
        report(f"Sửa có mục tiêu {turn}/2 · {len(todo)} ca")
        rows = {c["test_case_id"]: c for c in data["test_cases"]}
        req = {r["requirement_id"]: r for r in data["requirements"]}
        payload = []
        for k, fields in todo.items():
            r = req[rows[k]["requirement_id"]]
            payload.append(
                {
                    "case": rows[k],
                    "errors": fields,
                    "requirement": r,
                    "rules": rules(r),
                    "sources": [
                        x["source_reference"]
                        for x in req.values()
                        if x["module"] == r["module"]
                    ],
                }
            )

        def parse(patches, todo=todo, rows=rows):
            if not isinstance(patches, dict) or patches.keys() - todo.keys():
                raise ValueError("Unexpected ID")
            updated = {}
            for k, patch in patches.items():
                if not isinstance(patch, dict) or patch.keys() - todo[k].keys():
                    raise ValueError("Unexpected field")
                new = Case.model_validate({**rows[k], **patch}).model_dump()
                if new != rows[k]:
                    updated[k] = new
            return updated

        try:
            updates = request(client, "repair", payload, opts, parse)
        except ValueError:
            failed.update(todo)
            break
        log.append({"round": turn, "targets": todo, "changed": list(updates)})
        if not updates:
            failed.update(todo)
            break
        candidate = dict(data, test_cases=[updates.get(k, c) for k, c in rows.items()])
        flags = check(candidate)
        for k in list(updates):
            if flags[k]["status"] == "Invalid" or flags[k]["unsupported"]:
                del updates[k]
        log[-1]["changed"] = list(updates)
        if not updates:
            continue
        changed = set(updates)
        newdata = [x for x in data["test_data"] if x["test_case_id"] not in changed]
        if data["test_data"]:
            from core.stages import stage

            try:
                fresh = stage(
                    client,
                    "test_data",
                    dict(data, test_cases=list(updates.values())),
                    report,
                )
            except ValueError:
                log[-1]["changed"] = []
                failed.update(changed)
                break
            used = {x["data_id"] for x in newdata}
            for i, x in enumerate(fresh):
                code = f"R{turn}-{i}"
                while code in used:
                    code += "-1"
                used.add(code)
                newdata.append(dict(x, data_id=code))
        data["test_cases"] = [updates.get(k, c) for k, c in rows.items()]
        data["test_data"] = newdata
        try:
            result = review(client, data, opts)
        except ValueError as exc:
            failed.update(changed)
            result = {
                **result,
                "findings": [
                    *result["findings"],
                    "Review sau sửa chưa hoàn tất · " + str(exc),
                ],
            }
            break
    failed.update(targets(data, result))
    for item in result.get("issues", []):
        if item["blocking"]:
            failed.add(item["test_case_id"])
    findings = result["findings"] + [
        k + " · Need Review · chưa sửa được" for k in failed
    ]
    final, flags = partition(data, findings)
    for k in failed:
        if flags[k]["status"] != "Invalid":
            flags[k]["status"] = "Need Review"
    from services.final_validation import validate_final

    return validate_final(
        data,
        {
            "changed_cases": [
                x["test_case_id"]
                for x in data["test_cases"]
                if x != original[x["test_case_id"]]
            ],
            "calendar_changes": adjusted,
            "conditions": data.get("_conditions", []),
            "initial_flags": first,
            "flags": flags,
            "review": result,
            "initial_review": initial,
            "repairs": log,
            "suggested": [
                c for c in data["test_cases"] if c not in final["test_cases"]
            ],
        },
    )
