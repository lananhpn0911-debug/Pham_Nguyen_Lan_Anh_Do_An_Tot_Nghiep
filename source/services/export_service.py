from io import BytesIO

from openpyxl import Workbook, load_workbook

from models.records import LABELS, MODELS
from services.coverage_service import audit
from services.manual_export import _sheet, manual_workbook
from utils.id_generator import display_cases, variants

OPTIONS = [
    "Manual Test",
    "Automation Test",
    "UAT",
    "Test Plan",
    "Test Data",
    "Requirements",
    "Test Scenarios",
    "Test Suite",
    "Full Project",
]


def label(key: str) -> str:
    return key.replace("_", " ").title().replace(" Id", " ID")


def matrix(data, extended=False):
    rows = []
    for r in data["requirements"]:
        rid = r["requirement_id"]
        scenarios = [
            s["scenario_id"]
            for s in data["test_scenarios"]
            if s["requirement_id"] == rid
        ]
        for sid in scenarios or [""]:
            cases = [c for c in data["test_cases"] if c["scenario_id"] == sid]
            for c in cases or [None]:
                ids = (
                    (variants(c) if c else ("", "", ""))
                    if extended
                    else [c["test_case_id"] if c else ""]
                )
                rows.append([rid, sid, *ids])
    if extended:
        from services.rule_checks import rules

        owners = {
            key: r["requirement_id"] for r in data["requirements"] for key in rules(r)
        }
        for c in data["test_cases"]:
            related = {
                owners[k.strip()]
                for k in c.get("rule_ids", "").split(",")
                if k.strip() in owners
            }
            for rid in sorted(related - {c["requirement_id"]}):
                rows.append([rid, c["scenario_id"], *variants(c)])
    return rows


def workbook(data: dict, only=None, project="TestGen AI", reference_date="") -> bytes:
    """Keep the six-sheet legacy export and offer individual, suite and full project layouts."""
    reference_date = data.get("_run", {}).get("reference_date") or reference_date
    full = only == "Full Project"
    suite = full or only in ("Test Suite", "Manual Test", "Automation Test", "UAT")
    if suite:
        book = load_workbook(BytesIO(manual_workbook(data, project, suite=True)))
        if only in OPTIONS[:3]:
            keep = book.worksheets[OPTIONS.index(only)]
            for ws in list(book):
                if ws != keep:
                    book.remove(ws)
        if full:
            cases = display_cases(data["test_cases"])
            mapping = {
                old["test_case_id"]: new["test_case_id"]
                for old, new in zip(data["test_cases"], cases)
            }
            data = dict(
                data,
                test_cases=cases,
                test_data=[
                    dict(x, test_case_id=mapping[x["test_case_id"]])
                    for x in data["test_data"]
                ],
            )
    else:
        book = Workbook()
        book.remove(book.active)

    def sheet(name, headers, rows, widths=None):
        ws = book.create_sheet(name)
        _sheet(
            ws,
            headers,
            widths or [24 if k.endswith("ID") else 38 for k in headers],
            rows,
        )

    for table, model in MODELS.items():
        if full and table == "test_cases":
            continue
        if not full and only and only not in (table, LABELS[table]):
            continue
        if table == "test_plans":
            lines = [
                ["Project Information", project],
                ["Reference Test Date", str(reference_date or "Need Confirmation")],
            ]
            p = next(iter(data[table]), {})
            for key in model.model_fields:
                lines.append(
                    [
                        "Risks and Mitigation" if key == "risks" else label(key),
                        p.get(key) or "Need Confirmation",
                    ]
                )
            for rid, _, point in audit(data)["points"]:
                if rid != "Test Plan":
                    lines.append([rid, point])
            sheet("Test Plan", ["Section", "Details"], lines, [32, 105])
        else:
            keys = list(model.model_fields)
            rows = [
                [
                    (
                        "\n".join(f"{i}. {s}" for i, s in enumerate(row[k], 1))
                        if isinstance(row.get(k), list)
                        else (
                            "null"
                            if row.get(k) is None
                            else '""'
                            if row.get(k) == ""
                            else row[k]
                        )
                        if table == "test_data" and k == "value"
                        else row.get(k, "")
                    )
                    for k in keys
                ]
                for row in data[table]
            ]
            sheet(LABELS[table], list(map(label, keys)), rows)
    if not only or full:
        headers = ["Requirement ID", "Scenario ID", "Test Case ID"]
        if full:
            headers += ["Automation ID", "UAT ID"]
        sheet("Traceability Matrix", headers, matrix(data, full))
    if full:
        checks = audit(data)
        points = (
            checks["points"]
            + [[i, "Review", v] for i, v in checks["issues"]]
            + [
                [i, "No valid case", "Review coverage"]
                for i in checks["validated_missing"]
            ]
            + [[i, "Unmapped rule", v] for i, v in checks["unvalidated_rules"].items()]
        )
        for k, v in data.get("_quality", {}).get("flags", {}).items():
            if v["reasons"]:
                points.append([k, v["status"], " · ".join(v["reasons"])])
        sheet("Open Points", ["ID", "Status", "Details"], points, [26, 28, 90])
        for name in ("Requirements", "Test Scenarios"):
            book.move_sheet(name, offset=-3)
        book.active = 0
    buf = BytesIO()
    if data.get("_run"):
        book.properties.identifier = data["_run"]["run_id"]
    book.save(buf)
    return buf.getvalue()


def subset(data, scope="validated"):
    """Select from an immutable run; never drop drafts from the database."""
    if scope not in {"validated", "draft", "review", "all"}:
        raise ValueError("Invalid export scope")
    from services.quality import check

    flags = data.get("_quality", {}).get("flags") or check(data)
    cases = []
    for c in data["test_cases"]:
        status = flags[c["test_case_id"]]["status"]
        if (
            scope == "all"
            or (scope == "draft" and c["review_status"] == "Draft")
            or (scope == "review" and status != "Validated")
            or (
                scope == "validated"
                and status == "Validated"
                and c["review_status"] != "Rejected"
            )
        ):
            cases.append(c)
    ids = {c["test_case_id"] for c in cases}
    return dict(
        data,
        test_cases=cases,
        test_data=[x for x in data["test_data"] if x["test_case_id"] in ids],
    )
