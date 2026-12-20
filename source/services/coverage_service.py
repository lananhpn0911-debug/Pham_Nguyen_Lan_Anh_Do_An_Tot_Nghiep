from services.issues import BLOCKING, point_kind
from services.rule_checks import defects, fingerprint, mismatch, rules, testable
from utils.date_utils import duration_issues


def audit(data):
    """Count only traceable, unique, reviewable cases. Rules require explicit mapping."""
    req = {r["requirement_id"]: r for r in data["requirements"]}
    targets = {k for k, r in req.items() if testable(r)}
    all_rules = {k: v for rid in targets for k, v in rules(req[rid]).items()}
    scenarios = {s["scenario_id"]: s["requirement_id"] for s in data["test_scenarios"]}
    issues = []
    points = []
    covered = set()
    mapped = set()
    seen = set()
    ids = set()
    for plan in data.get("test_plans", []):
        if plan.get("open_points"):
            points.append(["Test Plan", "Need Confirmation", plan["open_points"]])
    for rid, r in req.items():
        if r.get("open_point") or rid not in targets:
            points.append(
                [
                    rid,
                    r.get("clarification") or "Need Clarification",
                    r.get("open_point") or r["description"],
                ]
            )
    cases = {x["test_case_id"]: x for x in data["test_cases"]}
    inconsistent = set()
    for item in data.get("test_data", []):
        cid = item["test_case_id"]
        if cid not in cases:
            issues.append([item["data_id"], "Thiếu Test Case"])
            continue
        if mismatch(cases[cid], item):
            inconsistent.add(cid)
            issues.append(
                [item["data_id"], "Test Data khác " + cid + " · " + item["field_name"]]
            )
    for c in data["test_cases"]:
        rid = c["requirement_id"]
        cid = c["test_case_id"]
        errors = defects(c)
        if rid in req:
            errors += duration_issues(c, req[rid]["business_rules"])
        if rid not in req or scenarios.get(c["scenario_id"]) != rid:
            errors.append("Sai liên kết")
        if cid in ids:
            errors.append("Trùng ID")
        ids.add(cid)
        key = fingerprint(c)
        if key in seen:
            errors.append("Trùng nội dung")
        seen.add(key)
        if c.get("open_point"):
            points.append([cid, "Need Clarification", c["open_point"]])
        selected = {x.strip() for x in c.get("rule_ids", "").split(",") if x.strip()}
        if rid in req and selected - all_rules.keys():
            errors.append("Sai mã Business Rule")
        issues.extend([cid, e] for e in errors)
        if (
            errors
            or cid in inconsistent
            or rid not in targets
            or c.get("review_status") == "Rejected"
            or (
                c.get("open_point")
                and point_kind(c["open_point"]) == BLOCKING
                and c.get("review_status") != "Approved"
            )
        ):
            continue
        covered.add(rid)
        mapped.update(selected)
    from services.quality import check

    flags = data.get("_quality", {}).get("flags") or check(data)
    linked = [
        c
        for c in cases.values()
        if c["requirement_id"] in targets
        and scenarios.get(c["scenario_id"]) == c["requirement_id"]
    ]
    valid = [
        c
        for c in linked
        if flags[c["test_case_id"]]["status"] == "Validated"
        and c["test_case_id"] not in inconsistent
        and c.get("review_status") != "Rejected"
    ]
    return {
        "linked": len({c["requirement_id"] for c in linked}),
        "validated": len({c["requirement_id"] for c in valid}),
        "approved": len(
            {
                c["requirement_id"]
                for c in linked
                if c.get("review_status") == "Approved"
            }
        ),
        "executed": sum(
            c.get("execution_status") in ("Pass", "Fail") for c in cases.values()
        ),
        "unvalidated_rules": {
            k: v
            for k, v in all_rules.items()
            if not any(
                k in {x.strip() for x in c.get("rule_ids", "").split(",")}
                for c in valid
            )
        },
        "validated_rules": len(
            {
                k.strip()
                for c in valid
                for k in c.get("rule_ids", "").split(",")
                if k.strip() in all_rules
            }
        ),
        "total": len(targets),
        "covered": len(covered),
        "missing": sorted(targets - covered),
        "validated_missing": sorted(targets - {c["requirement_id"] for c in valid}),
        "rules": len(all_rules),
        "mapped": len(mapped),
        "missing_rules": {k: v for k, v in all_rules.items() if k not in mapped},
        "issues": issues,
        "points": points,
    }
