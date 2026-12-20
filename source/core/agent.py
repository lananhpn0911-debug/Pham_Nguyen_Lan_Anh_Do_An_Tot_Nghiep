"""Orchestrate atomic generation and targeted extensions."""

import json

from core.stages import encode, generate, prompt, stage
from core.validators import validate
from database import repository as repo
from models.records import LABELS, MODELS
from services.rule_checks import fingerprint, rules, testable
from utils.date_utils import calendar_context
from utils.id_generator import allocate

__all__ = [
    "DEPENDENTS",
    "FLOW",
    "generate",
    "regenerate",
    "run",
    "save_extension",
    "stage",
    "supplement",
]
FLOW = list(MODELS)[:3]
DEPENDENTS = {
    "requirements": FLOW[1:] + ["test_plans", "test_data"],
    "test_scenarios": ["test_cases", "test_data"],
    "test_cases": ["test_data"],
}


def supplement(client, data, options, gaps, report):
    """Append only reviewed gaps. Never replace an existing ID or execution result."""
    scenarios = list(data["test_scenarios"])
    cases = list(data["test_cases"])
    added = []
    requirements = {r["requirement_id"]: r for r in data["requirements"] if testable(r)}
    for gap in gaps:
        rid = gap["requirement_id"]
        if rid not in requirements:
            continue
        sid = gap["scenario_id"]
        existing = next(
            (
                s
                for s in scenarios
                if s["scenario_id"] == sid and s["requirement_id"] == rid
            ),
            None,
        )
        if sid and not existing:
            raise ValueError("Liên kết Scenario đã thay đổi.")
        if not existing:
            n = len(scenarios) + 1
            while any(x["scenario_id"] == f"SUP-{n}" for x in scenarios):
                n += 1
            r = requirements[rid]
            existing = {
                "scenario_id": f"SUP-{n}",
                "requirement_id": rid,
                "module": r.get("module") or r["requirement_name"],
                "scenario_name": gap["condition"],
                "description": gap["condition"],
                "priority": r["priority"],
                "scenario_type": "Business Rule",
            }
        context = dict(
            data,
            _options=options,
            _gap=gap["condition"],
            test_cases=cases,
            test_scenarios=[existing],
        )
        new = stage(client, "test_cases", context, report)
        for c in new:
            if any(fingerprint(c) == fingerprint(other) for other in cases):
                continue
            allocate([c], cases)
            if existing not in scenarios:
                scenarios.append(existing)
            cases.append(c)
            added.append(c)
    if not added:
        return {}
    changes = {"test_scenarios": scenarios, "test_cases": cases}
    if data["test_data"] or "Test Data" in options["outputs"]:
        extra = stage(
            client, "test_data", dict(data, _options=options, test_cases=added), report
        )
        old = list(data["test_data"])
        used = {r["data_id"] for r in old}
        for row in extra:
            n = len(used) + 1
            while f"DATA-{n}" in used:
                n += 1
            row["data_id"] = f"DATA-{n}"
            used.add(row["data_id"])
        changes["test_data"] = old + extra
    return changes


def _cached_analysis(client, meter, data, uid, pid, meta, report):
    """Keep the existing cache namespace for unchanged requirement analysis."""
    table = "requirements"
    from hashlib import sha256

    config = [
        "1.4",
        data["documents"],
        data["_options"],
        client.model,
        str(getattr(client, "temperature", "")),
        str(getattr(client, "max_tokens", "")),
        str(getattr(getattr(client, "sdk", None), "base_url", "")).split("?")[0],
        prompt("requirement"),
        MODELS[table].model_json_schema(),
    ]
    key = sha256(encode(config).encode()).hexdigest()
    with repo.owned(uid, pid) as db:
        hit = db.execute(
            "SELECT payload FROM analysis_cache WHERE project=? AND digest=?",
            (pid, key),
        ).fetchone()
    meta["cache_hit"] = bool(hit)
    if hit:
        rows = validate(table, json.loads(hit[0]), data)
    else:
        rows = stage(meter, table, data, report)
        with repo.owned(uid, pid, True) as db:
            db.execute(
                "INSERT OR REPLACE INTO analysis_cache VALUES(?,?,?)",
                (pid, key, encode(rows)),
            )
    return rows


def run(client, uid: int, pid: int, tables: list, original: dict, report, options=None):
    """Commit only after every selected stage succeeds."""
    from copy import deepcopy

    if not tables:
        raise ValueError("Chưa chọn bước xử lý.")
    data = deepcopy(original)
    data["_options"] = dict(options or repo.preferences(uid, pid))
    data["_options"]["reference_date"] = calendar_context(
        data["_options"].get("reference_date")
    )["Reference Test Date"]
    import time

    from services.compact import Meter, manual, reviewed
    from services.quality import partition

    meter = Meter(client, report)
    start = time.monotonic()
    meta = repo.start_run(uid, pid, getattr(client, "model", None), data["_options"])
    quality = {}

    def finish(status):
        tokens = getattr(client, "tokens", None)
        meta.update(
            status=status,
            seconds=round(time.monotonic() - start, 2),
            tokens=tokens if isinstance(tokens, int) else None,
        )

    changes = {}
    if "test_cases" in tables and "test_scenarios" not in tables:
        _, last = repo.current_run(uid, pid, original)
        data["_conditions"] = last.get("conditions", [])
    try:
        for table in tables:
            if (
                table == "test_scenarios"
                and data["requirements"]
                and not any(testable(r) for r in data["requirements"])
            ):
                raise ValueError(
                    "Cần xác nhận yêu cầu. Hãy sinh riêng Requirements và kiểm tra Open Points trước."
                )
            if (
                table == "test_data"
                and "test_cases" in tables
                and data.get("_conditions")
            ):
                continue
            name = {
                "requirements": "Requirement Analysis",
                "test_scenarios": "Test Condition Design",
                "test_cases": "Manual Generation",
                "test_data": "Test Data Generation",
                "test_plans": "Test Plan",
            }[table]
            with meter.stage(name):
                if (
                    table == "requirements"
                    and data["_options"].get("cache", True)
                    and isinstance(getattr(client, "model", None), str)
                ):
                    rows = _cached_analysis(client, meter, data, uid, pid, meta, report)
                elif table == "test_cases" and data.get("_conditions"):
                    rows = manual(meter, data)
                else:
                    rows = stage(meter, table, data, report)
            if table == "requirements":
                report(f"Business Rule Extraction · {sum(len(rules(r)) for r in rows)}")
            data[table] = changes[table] = rows
            for child in DEPENDENTS.get(table, []):
                data[child] = changes[child] = []
        if not changes:
            raise ValueError("Chưa có yêu cầu đủ điều kiện.")
        if (
            "test_cases" in tables
            and data.get("_conditions")
            and "test_cases" in changes
        ):
            quality = reviewed(meter, data, "test_data" in tables)
            changes["test_cases"] = data["test_cases"]
            changes["test_data"] = data["test_data"]
            if quality["calendar_changes"]:
                changes["test_scenarios"] = data["test_scenarios"]
        elif "test_cases" in tables and "test_cases" in changes:
            from services.date_fields import isolate_periods

            adjustments = isolate_periods(data)
            official, flags = partition(data)
            quality = {
                "flags": flags,
                "suggested": [
                    c for c in data["test_cases"] if c not in official["test_cases"]
                ],
            }
            quality["conditions"] = data.get("_conditions", [])
            if data["_options"].get("review"):
                from services.repair import cycle

                report("AI Review")
                official, quality = cycle(client, data, report)
            quality["calendar_changes"] = adjustments + quality.get(
                "calendar_changes", []
            )
            if adjustments:
                changes["test_scenarios"] = data["test_scenarios"]
            for k in ("test_cases", "test_data"):
                changes[k] = official[k]
        if "test_scenarios" in tables:
            quality.setdefault("conditions", data.get("_conditions", []))
        meta["stages"] = meter.stats
        report("Đang lưu kết quả")
        finish("completed")
        repo.save(
            uid,
            pid,
            original,
            changes,
            "AI hoàn tất " + " → ".join(LABELS[t] for t in tables) + " · cập nhật",
            run=meta,
            quality=quality,
        )
        return quality
    except Exception:
        finish("failed")
        with repo.owned(uid, pid, True) as db:
            repo.store_run(db, pid, meta)
            repo.event(db, pid, "AI thất bại · " + LABELS[table])
        raise


def regenerate(client, data: dict, options: dict, old: dict, report) -> dict:
    """Regenerate one unused draft and its data in a single transaction at the caller."""
    if (
        old["execution_status"] != "Not Run"
        or old["review_status"] != "Draft"
        or old.get("evidence")
        or old.get("actual_result")
    ):
        raise ValueError("Chỉ sinh lại bản nháp chưa thực thi và chưa có bằng chứng.")
    sid = old["scenario_id"]
    scenarios = [s for s in data["test_scenarios"] if s["scenario_id"] == sid]
    context = dict(data, _options=options, _replace=old, test_scenarios=scenarios)
    rows = stage(client, "test_cases", context, report)
    if len(rows) != 1:
        raise ValueError("Cần đúng một ca thay thế. Đã giữ nguyên dữ liệu.")
    replacement = rows[0]
    for key in (
        "test_case_id",
        "scenario_id",
        "requirement_id",
        "module",
        "module_code",
        "approver",
        "notes",
    ):
        replacement[key] = old.get(key, "")
    changes = {
        "test_cases": [
            replacement if x["test_case_id"] == old["test_case_id"] else x
            for x in data["test_cases"]
        ]
    }
    untouched = [
        r for r in data["test_data"] if r["test_case_id"] != old["test_case_id"]
    ]
    if len(untouched) < len(data["test_data"]) or "Test Data" in options["outputs"]:
        fresh = stage(
            client, "test_data", dict(data, _options=options, test_cases=rows), report
        )
        used = {r["data_id"] for r in untouched}
        for i, row in enumerate(fresh, 1):
            code = f"{old['test_case_id']}-D{i}"
            while code in used:
                code += "-1"
            row["data_id"] = code
            used.add(code)
        changes["test_data"] = untouched + fresh
    return changes


def save_extension(client, uid, pid, data, updates, options, action):
    """Gate only newly generated records, keeping previous human decisions intact."""
    from services.quality import check

    meta = repo.start_run(uid, pid, client.model, options)
    try:
        candidate = {**data, **updates}
        flags = check(candidate)
        suggested = []
        for c in updates["test_cases"]:
            if c in data["test_cases"]:
                continue
            flag = flags[c["test_case_id"]]
            if flag["unsupported"] or flag["status"] == "Invalid":
                if any(
                    x["test_case_id"] == c["test_case_id"] for x in data["test_cases"]
                ):
                    raise ValueError("Giữ nguyên ca cũ. " + " · ".join(flag["reasons"]))
                suggested.append(c)
        updates["test_cases"] = [c for c in updates["test_cases"] if c not in suggested]
        ids = {c["test_case_id"] for c in updates["test_cases"]}
        if "test_data" in updates:
            updates["test_data"] = [
                x for x in updates["test_data"] if x["test_case_id"] in ids
            ]
        meta.update(status="completed", tokens=client.tokens)
        repo.save(
            uid,
            pid,
            data,
            updates,
            action,
            run=meta,
            quality={"flags": flags, "suggested": suggested},
        )
    except Exception:
        meta["status"] = "failed"
        with repo.owned(uid, pid, True) as db:
            repo.store_run(db, pid, meta)
        raise
