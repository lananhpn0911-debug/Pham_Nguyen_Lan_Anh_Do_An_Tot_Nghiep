"""One issue belongs to one case and one field. Severity drives blocking."""

import re

from pydantic import AliasChoices, BaseModel, Field

BLOCKING = "Blocking Business Question"
DETAIL = "Non-blocking Implementation Detail"
OPTIONAL = "Optional Improvement"


def point_kind(text):
    if re.search(
        r"đúng ngày|quá hạn|thời hạn|thứ tự ưu tiên|giới hạn|phân biệt hoa|khoảng trắng|ngày nghỉ|business rule|eligibility|deadline|whether|có được phép|quy tắc|công thức|quyền truy cập|cộng \d+",
        text,
        re.IGNORECASE,
    ):
        return BLOCKING
    if re.search(
        r"locator|xpath|css selector|endpoint|giao diện|cách quan sát|tên (?:trường|nút)|màn hình|button|thông báo|error message|screen|label|implementation",
        text,
        re.IGNORECASE,
    ):
        return DETAIL
    if re.search("tùy chọn|cải thiện|optional|suggestion", text, re.IGNORECASE):
        return OPTIONAL
    return BLOCKING


class Issue(BaseModel):
    test_case_id: str
    field: str
    issue_code: str = "LEGACY"
    severity: str = "ERROR"
    description: str = Field(validation_alias=AliasChoices("description", "reason"))
    source_reference: str = ""
    suggested_fix: str = ""
    blocking: bool = True


def normalized(items):
    levels = ["INFO", "WARNING", "ERROR", "CRITICAL"]
    result = {}
    for raw in items:
        obj = Issue.model_validate(raw).model_dump()
        field = obj["field"]
        code = obj["issue_code"] = obj["issue_code"].upper()
        sev = obj["severity"].upper()
        if code in {"CONFIRMED", "OK", "PASS", "CORRECT", "NO_ISSUE"}:
            continue
        if field.startswith(("automation_", "acceptance_")):
            continue
        if code in {
            "UI_DETAIL",
            "LOCATOR",
            "MISSING_MESSAGE",
            "BUTTON_NAME",
            "IMPLEMENTATION_DETAIL",
        }:
            sev = "INFO"
        elif field == "priority" or code in {
            "SEMANTIC_DUPLICATE",
            "FIELD_NAME",
            "NAMING",
            "FORMAT",
            "PRESENTATION",
            "OPTIONAL",
        }:
            sev = "WARNING"
        elif code in {
            "CONTRADICTION",
            "WRONG_FORMULA",
            "UNSUPPORTED_CORE",
            "BUSINESS_RULE",
            "DATE_CONFLICT",
        }:
            sev = "CRITICAL"
        elif code in {
            "DATA_MISMATCH",
            "MISSING_STEP",
            "MISSING_RULE",
            "MISSING_INPUT",
            "UNVERIFIABLE",
        }:
            sev = "ERROR"
        if sev not in levels:
            raise ValueError("Invalid severity")
        obj.update(severity=sev, blocking=sev in levels[2:])
        key = (obj["test_case_id"], field, code)
        if key not in result or levels.index(sev) > levels.index(
            result[key]["severity"]
        ):
            result[key] = obj
    return list(result.values())


def local(cid, field, code, severity, message, source=""):
    return Issue(
        test_case_id=cid,
        field=field,
        issue_code=code,
        severity=severity,
        description=message,
        source_reference=source,
        blocking=severity in {"ERROR", "CRITICAL"},
    ).model_dump()


def merge(flags, items):
    for item in normalized(items):
        flag = flags.get(item["test_case_id"])
        if flag is None:
            continue
        flag["issues"] = normalized(flag.get("issues", []) + [item])
        flag["reasons"] = list(dict.fromkeys(x["description"] for x in flag["issues"]))
        if item["blocking"] and flag["status"] != "Invalid":
            flag["status"] = (
                "Invalid" if item["severity"] == "CRITICAL" else "Need Review"
            )
        if item["issue_code"] == "UNSUPPORTED_CORE":
            flag["unsupported"] = True
    return flags
