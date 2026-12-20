"""Shared checks for source rules, case structure and individual input values."""

import re

from utils.date_utils import date_issues


def testable(r):
    return r.get("requirement_type", "").casefold() not in {
        "assumption",
        "open point",
        "derived test condition",
    } and r.get("clarification", "").strip().casefold() not in {
        "conflict",
        "need clarification",
        "need confirmation",
        "blocked",
    }


def rules(r):
    entries = [
        v.strip()
        for v in r["business_rules"].splitlines()
        if v.strip() not in {"", "-", "N/A"}
    ]
    return {f"{r['requirement_id']}.BR{i}": v for i, v in enumerate(entries, 1)}


def fingerprint(c):
    return tuple(
        v
        for v in [
            c.get("requirement_id", ""),
            c.get("rule_ids", ""),
            c.get("test_case_title", ""),
            c.get("test_type", ""),
            c.get("actor", ""),
            c.get("open_point", ""),
            c.get("reference_date", ""),
            c.get("automation_steps", ""),
            c.get("automation_assertions", ""),
            c.get("acceptance_steps", ""),
            c.get("acceptance_scenario", ""),
            c.get("acceptance_criteria", ""),
            c["module"],
            c["preconditions"],
            *c["test_steps"],
            c["test_data"],
            c["expected_result"],
        ]
    )


def defects(c):
    issues = date_issues(c)
    if len(c["test_steps"]) < 2 or any(len(s.strip()) < 3 for s in c["test_steps"]):
        issues.append("Thiếu bước thao tác cụ thể")
    for field in ("preconditions", "expected_result", "test_data"):
        text = c[field].strip().lower().rstrip(".")
        if len(text) < 3 or text in {
            "n/a",
            "valid data",
            "dữ liệu hợp lệ",
            "hệ thống hoạt động đúng",
            "hoạt động đúng",
            "works as expected",
            "success",
            "đúng yêu cầu",
            "as expected",
            "thành công",
        }:
            issues.append("Cần cụ thể hóa " + field)
    return issues


def mismatch(case, item):
    # Only the first space after the delimiter belongs to the label.
    fields = {}
    for part in re.split(r"[;\n]", case["test_data"]):
        key, sep, value = part.partition(":")
        if sep:
            fields[key.strip().casefold()] = value.removeprefix(" ")
    expected = fields.get(item["field_name"].strip().casefold())
    if expected is None:
        return False
    if expected.casefold() in ("để trống", "(để trống)", "empty string"):
        expected = ""
    elif expected == "null":
        expected = None
    elif (
        len(expected) >= 2 and expected[0] == expected[-1] and expected[0] in ("'", '"')
    ):
        expected = expected[1:-1]
    return expected != item["value"]
