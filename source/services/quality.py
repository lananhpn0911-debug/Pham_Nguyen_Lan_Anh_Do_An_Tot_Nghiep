"""Deterministic checks on stored records. Never modify human decisions."""

import re
from collections import defaultdict
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher

from services.rule_checks import defects, rules, testable
from utils.date_utils import duration_issues, increment

DATE = r"\b(?:\d{4}-\d\d-\d\d|\d{1,2}/\d{1,2}/\d{4})\b"


def dates(text):
    for match in re.finditer(DATE, text or ""):
        try:
            yield datetime.strptime(
                match[0], "%Y-%m-%d" if "-" in match[0] else "%d/%m/%Y"
            ).date()
        except ValueError:
            continue


def due(c):
    for field in [c["test_data"], c["preconditions"], *c["test_steps"]]:
        for line in field.splitlines():
            m = re.search(
                r"(?:current due date|hạn(?: trả)?(?: hiện tại| cũ)?|due(?: date)?|ngày đến hạn)\s*(?:là|is|:|=)?\s*("
                + DATE
                + ")",
                line.replace("_", " "),
                re.IGNORECASE,
            )
            if m:
                return next(dates(m[1]), None)


def expected_date(c):
    text = c["expected_result"].replace("_", " ")
    m = re.search(
        r"(?:(?<!gia )hạn (?:trả )?mới|new due date)[^0-9\n]{0,60}(" + DATE + ")",
        text,
        re.IGNORECASE,
    )
    change = re.search(
        r"(?:từ|from)\s+" + DATE + r"\s+(?:thành|sang|đến|to)\s+(" + DATE + ")",
        text,
        re.IGNORECASE,
    )
    return next(dates(change[1] if change else m[1] if m else text), None)


def timing(c, source, items=()):
    errors = duration_issues(c, source)
    title = c["test_case_title"].lower()

    text = (title + " " + c["preconditions"]).lower()
    base = due(c)
    if any(
        re.search(r"\{(?:REF|YEAR_END|MONTH_END|LEAP_DAY|NEXT_MONTH_END)", str(v))
        for v in c.values()
    ):
        errors.append("Biểu thức ngày chưa tính")
    if base:
        try:
            ref = date.fromisoformat(c["reference_date"])
        except (KeyError, ValueError):
            return errors + ["Thiếu ngày tham chiếu hợp lệ"]
        if not re.search("mô phỏng|lịch sử|historical|simulat", text):
            if (
                re.search(r"(?<!chưa )(?<!không )quá hạn|(?<!not )overdue", text)
                and base >= ref
            ):
                errors.append("Chưa quá hạn vào ngày tham chiếu")
            if re.search("chưa quá hạn|not overdue", text) and base < ref:
                errors.append("Đã quá hạn vào ngày tham chiếu")
            if re.search("đúng ngày đến hạn|đúng hạn trả", title) and base != ref:
                errors.append("Sai ngày đến hạn")
            m = re.search(r"quá hạn\s+(\d+|một)\s*ngày", text)
            if m and (ref - base).days != int(m[1].replace("một", "1")):
                errors.append("Sai số ngày quá hạn")
        for item in items:
            if (
                re.search(
                    "hạn trả hiện tại|current due date|^due date$",
                    item["field_name"].replace("_", " "),
                    re.IGNORECASE,
                )
                and next(dates(item["value"]), None) != base
            ):
                errors.append("Hạn trả trong Test Data khác Manual")
        end = expected_date(c)
        if end is None and re.search(
            "giữ nguyên|không thay đổi|unchanged", c["expected_result"], re.IGNORECASE
        ):
            end = base
        for item in items:
            name = item["field_name"].replace("_", " ").lower()
            if (
                name in {"expected new due date", "new due date", "hạn trả mới"}
                and item["value"] is None
                and end == base
                and re.search(
                    "giữ nguyên|không thay đổi|unchanged",
                    c["expected_result"],
                    re.IGNORECASE,
                )
            ):
                continue
            if (
                name in {"expected new due date", "new due date", "hạn trả mới"}
                and next(dates(item["value"]), None) != end
            ):
                errors.append("Ngày mong đợi trong Test Data khác Manual")
            if (
                name in {"reference date", "reference test date", "ngày tham chiếu"}
                and next(dates(item["value"]), None) != ref
            ):
                errors.append("Ngày tham chiếu trong Test Data khác Manual")
        for part in [
            c["preconditions"],
            *c["test_steps"],
            c["test_data"],
            c["expected_result"],
        ]:
            for raw in re.findall(
                r"(?:current due date|hạn trả hiện tại)(?: của [^\d\n]{1,32})?\s*(?:là|is|:|=)?\s*("
                + DATE
                + ")",
                part.replace("_", " "),
                re.IGNORECASE,
            ):
                if next(dates(raw), None) != base:
                    errors.append("Ngày hiện tại không nhất quán giữa các trường")
        if (
            re.search(
                r"expected_new_due_date|(?<!gia )hạn (trả )?mới|new due date",
                c["expected_result"],
                re.IGNORECASE,
            )
            and not end
            and not re.search(
                "không thay đổi|unchanged", c["expected_result"], re.IGNORECASE
            )
        ):
            errors.append("Open Point · thiếu giá trị ngày mong đợi cụ thể")
        period = increment(source)
        if end and re.search(
            "từ chối|không cho|không được|reject|denied",
            c["expected_result"],
            re.IGNORECASE,
        ):
            if end != base:
                errors.append("Hạn trả thay đổi khi từ chối")
        elif end and re.search(
            "hạn (?:trả )?mới|new due date|expected_new_due_date|thành công",
            c["expected_result"],
            re.IGNORECASE,
        ):
            if period is None:
                errors.append("Open Point · chưa xác định cách tính hạn")
            else:
                try:
                    if base + timedelta(days=period) != end:
                        errors.append("Sai hạn mới")
                except OverflowError:
                    errors.append("Khoảng ngày không hợp lệ")
            if (
                "tháng" in title
                and re.search("qua tháng|chuyển tháng|cuối tháng|sang tháng", title)
                and (base.year, base.month) == (end.year, end.month)
            ):
                errors.append("Không chuyển tháng")
            if (
                re.search("qua năm|chuyển năm|sang năm", title)
                and base.year == end.year
            ):
                errors.append("Không chuyển năm")
    return list(dict.fromkeys(errors))


def clean(text):
    return " ".join(text.casefold().split())


def similarity(a, b):
    return SequenceMatcher(None, clean(a), clean(b), autojunk=False).ratio()


def duplicate(a, b):
    if a["requirement_id"] != b["requirement_id"]:
        return ""
    if set(map(str.strip, a.get("rule_ids", "").split(","))) != set(
        map(str.strip, b.get("rule_ids", "").split(","))
    ):
        return ""
    fields = ("test_case_title", "preconditions", "test_data", "expected_result")
    if all(
        a.get(k) == b.get(k)
        for k in (
            *fields,
            "test_steps",
            "test_type",
            "actor",
            "module",
            "reference_date",
            "open_point",
            "automation_steps",
            "automation_assertions",
            "acceptance_scenario",
            "acceptance_steps",
            "acceptance_criteria",
        )
    ):
        return "Exact Duplicate"

    def boundaries(row):
        return dict(
            re.findall(
                r"(?m)^([^:=\n]+)[:=]\s*([-+]?\d+(?:[.,]\d+)?|\d{4}-\d{2}-\d{2})\s*$",
                row["test_data"],
            )
        )

    if "boundary" in a["test_type"].casefold():
        left, right = boundaries(a), boundaries(b)
        if any(left[k] != right[k] for k in left.keys() & right.keys()):
            return "Similar but Valid"
    if a.get("actor") and b.get("actor") and a["actor"] != b["actor"]:
        return "Similar but Valid"
    objective, setup, inputs, outcome = [similarity(a[k], b[k]) for k in fields]
    if a["test_data"] != b["test_data"] and clean(a["test_data"]) == clean(
        b["test_data"]
    ):
        return "Similar but Valid"
    if (
        a["scenario_id"] == b["scenario_id"]
        and due(a) == due(b)
        and a["test_type"] == b["test_type"]
        and outcome > 0.65
        and setup > 0.55
        and objective > 0.52
        and inputs > 0.65
    ):
        return "Semantic Duplicate"
    if max(objective, setup) < 0.52 or outcome < 0.48:
        return ""
    if (
        a["test_type"] != b["test_type"]
        or a["test_data"] != b["test_data"]
        or due(a) != due(b)
    ):
        return "Similar but Valid"
    if (objective + setup + inputs + outcome) / 4 >= 0.72:
        return "Semantic Duplicate"
    return ""


def evidence(r, docs):
    return bool(
        r
        and testable(r)
        and r.get("requirement_type", "").casefold()
        not in {"assumption", "open point", "derived test condition"}
        and clean(r["source_reference"])
        and clean(r["source_reference"]) in clean(docs.get(r["source_document"], ""))
    )


def _duplicate_match(c, base, previous):
    """Keep exact matches ahead of candidates for manual review."""
    kind = other = ""
    expected = expected_date(c)
    for old in previous:
        match = duplicate(c, old)
        if (
            not match
            and c["requirement_id"] != old["requirement_id"]
            and base
            and expected
            and expected > base
            and base == due(old)
            and expected == expected_date(old)
            and {x.strip() for x in c.get("rule_ids", "").split(",") if x.strip()}
            & {x.strip() for x in old.get("rule_ids", "").split(",") if x.strip()}
        ):
            match = "Semantic Duplicate"
        if match and (
            not kind or match == "Exact Duplicate" or kind == "Similar but Valid"
        ):
            kind, other = match, old["test_case_id"]
        if kind == "Exact Duplicate":
            break
    return kind, other


def check(data: dict, findings=()) -> dict:
    """Return per-case quality flags without changing submitted rows."""
    from services.issues import DETAIL, OPTIONAL, local, normalized, point_kind

    req = {r["requirement_id"]: r for r in data["requirements"]}
    available = {key for x in req.values() for key in rules(x)}
    positive = {
        s["scenario_id"]
        for s in data["test_scenarios"]
        if s.get("scenario_type") == "Positive"
    }
    scenarios = {s["scenario_id"]: s["requirement_id"] for s in data["test_scenarios"]}
    docs = {d["name"]: d["content"] for d in data.get("documents", [])}
    rows = {}
    datums = defaultdict(list)
    for datum in data.get("test_data", []):
        datums[datum["test_case_id"]].append(datum)
    previous = []
    for c in data["test_cases"]:
        cid = c["test_case_id"]
        rid = c["requirement_id"]
        r = req.get(rid)
        invalid = defects(c)
        unsupported = []
        review = []
        if (
            not r
            or scenarios.get(c["scenario_id"]) != rid
            or {x.strip() for x in c.get("rule_ids", "").split(",") if x.strip()}
            - available
        ):
            invalid.append("Sai liên kết yêu cầu hoặc quy tắc")
        if not evidence(r, docs):
            unsupported.append(
                "Thiếu trích dẫn nguồn hợp lệ hoặc yêu cầu chưa xác nhận"
            )
        source = docs.get(r["source_document"], "") if r else ""
        body = " ".join(
            [
                c["test_case_title"],
                c["preconditions"],
                *c["test_steps"],
                c["expected_result"],
            ]
        )
        for pattern in [
            r"/api/[\w/-]+",
            r"\d+\s*(?:ký tự|characters)",
            r"phân biệt hoa thường|xoá khoảng trắng|tự động loại bỏ khoảng trắng|khóa tài khoản|tài khoản bị khóa",
            r"(?:nút|màn hình|button|screen)\s+[“\"'][^”\"']+[”\"']",
            r"quyền quản trị|admin only|định dạng email",
        ]:
            for m in re.finditer(pattern, body, re.IGNORECASE):
                if clean(m[0]) not in clean(source):
                    (
                        review
                        if re.search(
                            r"^/api/|^(?:nút|màn hình|button|screen)",
                            m[0],
                            re.IGNORECASE,
                        )
                        else unsupported
                    ).append("SRS chưa nêu " + m[0])
        for message in re.findall(
            r'(?:thông báo|lỗi|message)\s*[: ]*\s*[“"]([^”"]+)[”"]',
            c["expected_result"],
            re.IGNORECASE,
        ):
            if clean(message) not in clean(source):
                unsupported.append("Thông báo chưa có căn cứ")
        category = point_kind(c["open_point"]) if c.get("open_point") else ""
        if category in (DETAIL, OPTIONAL):
            review.append(c["open_point"])
        elif c.get("open_point"):
            formula = increment(c["open_point"])
            end = expected_date(c)
            base_date = due(c)
            if (
                not re.search(
                    "hoặc|ngoại lệ|không rõ|ngày nghỉ|ngày lễ|holiday|except",
                    c["open_point"],
                    re.IGNORECASE,
                )
                and formula
                and base_date
                and end
                and (end - base_date).days == formula
                and any(
                    evidence(other_req, docs)
                    and r
                    and other_req["module"] == r["module"]
                    and increment(other_req["source_reference"]) == formula
                    for other_req in req.values()
                )
            ):
                review.append(
                    "Đã tìm thấy phép tính trong nguồn cùng module. Cần rà lại liên kết chéo · "
                    + c["open_point"]
                )
            elif (
                "không giả định" in c["open_point"].lower()
                or "không xác nhận nội dung thông báo" in c["open_point"].lower()
            ) and "thông báo" not in c["expected_result"].lower():
                review.append(c["open_point"])
            else:
                unsupported.append(c["open_point"])
        if re.search(
            r"hoạt động đúng|theo (?:đúng )?quy định|chấp nhận hoặc từ chối|cập nhật phù hợp|có thể .*hoặc|as expected|works correctly|according to policy",
            c["expected_result"],
            re.IGNORECASE,
        ):
            unsupported.append(
                "Open Point · kết quả chưa thể xác định đạt hoặc không đạt"
            )
        if re.search(
            "không bị từ chối (?:bởi|vì)|not rejected (?:by|because)",
            c["expected_result"],
            re.IGNORECASE,
        ) and not re.search(
            "thành công|được chấp nhận|success", c["expected_result"], re.IGNORECASE
        ):
            unsupported.append("Open Point · chưa nêu kết quả cuối cùng")

        if r and rules(r) and not c.get("rule_ids", "").strip():
            review.append("Thiếu Rule ID")
        base = due(c)
        if (
            base
            and base.isoformat() == c.get("reference_date")
            and not re.search(
                "đúng ngày|bao gồm ngày|on the due date|inclusive",
                source,
                re.IGNORECASE,
            )
        ):
            unsupported.append("Open Point · chưa nêu hành vi đúng ngày đến hạn")
        if re.search(
            "chữ hoa|chữ thường|case.sensitive|trim|khoảng trắng|ngày nghỉ|ngày lễ|đã (?:hủy|huỷ)|thứ tự ưu tiên|tài khoản .*khóa",
            body,
            re.IGNORECASE,
        ):
            for token in re.findall(
                "chữ hoa|chữ thường|case.sensitive|trim|khoảng trắng|ngày nghỉ|ngày lễ|đã (?:hủy|huỷ)|thứ tự ưu tiên|tài khoản .*?khóa",
                body,
                re.IGNORECASE,
            ):
                if clean(token) not in clean(source):
                    unsupported.append("Chưa có căn cứ cho " + token)
        related = "\n".join(
            x["source_reference"]
            for x in req.values()
            if r and x["module"] == r["module"] and evidence(x, docs)
        )

        dates_bad = timing(
            c,
            r["source_reference"]
            if r and increment(r["source_reference"]) is not None
            else related,
            datums[cid],
        )
        for issue in dates_bad:
            (unsupported if issue.startswith("Open Point") else invalid).append(issue)
        from services.rule_checks import mismatch

        for datum in datums[cid]:
            if mismatch(c, datum):
                review.append("Test Data khác Manual · " + datum["field_name"])
        kind, other = _duplicate_match(c, base, previous)
        previous.append(c)
        for finding in findings:
            if re.search(r"(?<![\w-])" + re.escape(cid) + r"(?![\w-])", finding):
                review.append(finding)
                if re.search(
                    r"Unsupported Case|ngoài phạm vi SRS|không được SRS quy định|unsupported assumption",
                    finding,
                    re.IGNORECASE,
                ):
                    unsupported.append(finding)
                if "Semantic Duplicate" in finding and kind != "Exact Duplicate":
                    links = [
                        x["test_case_id"]
                        for x in previous[:-1]
                        if x["test_case_id"] in finding
                    ]
                    if links:
                        kind, other = "Semantic Duplicate", links[0]
        if kind == "Exact Duplicate":
            invalid.append(kind + " · " + other)
        if kind == "Semantic Duplicate":
            review.append(kind + " · " + other)
        issues = []

        def emit(field, code, level, msg, case_id=cid, requirement=r, bucket=issues):
            bucket.append(
                local(
                    case_id,
                    field,
                    code,
                    level,
                    msg,
                    requirement["source_reference"] if requirement else "",
                )
            )

        if r and c["scenario_id"] in positive:
            setup = clean(c["preconditions"])
            evidence_text = clean(" ".join([setup, c["test_data"], *c["test_steps"]]))
            explicit = [
                clean(x)
                for x in r.get("conditions", "").splitlines()
                if clean(x) not in ("", "-", "n/a", "none")
            ]
            if (
                setup
                in ("n/a", "none", "-", "không có", "unknown", "need confirmation")
                and explicit
            ):
                emit(
                    "preconditions",
                    "MISSING_PRECONDITION",
                    "ERROR",
                    "Thiếu điều kiện thành công đã nêu trong Requirement.",
                )
            elif any(
                len(x.split()) >= 3
                and x in clean(r["source_reference"])
                and not set(x.split()).intersection(evidence_text.split())
                for x in explicit
            ):
                emit(
                    "preconditions",
                    "CHECK_PRECONDITION",
                    "ERROR",
                    "Đối chiếu điều kiện tiên quyết với trích dẫn nguồn.",
                )
        for msg in invalid:
            if msg in dates_bad:
                emit("test_data", "DATE_CONFLICT", "CRITICAL", msg)
            elif "liên kết" in msg:
                emit("rule_ids", "MISSING_RULE", "ERROR", msg)
            elif "bước" in msg:
                emit("test_steps", "MISSING_STEP", "ERROR", msg)
            elif "Duplicate" in msg:
                emit("test_case_title", "EXACT_DUPLICATE", "CRITICAL", msg)
            else:
                emit("expected_result", "UNVERIFIABLE", "ERROR", msg)
        for msg in unsupported:
            if "Thông báo" in msg or "kết quả" in msg:
                emit("expected_result", "UNVERIFIABLE", "ERROR", msg)
            else:
                emit("open_point", "UNSUPPORTED_CORE", "CRITICAL", msg)
        for msg in review:
            if "Test Data khác" in msg:
                emit("test_data", "DATA_MISMATCH", "ERROR", msg)
            elif "Thiếu Rule" in msg:
                emit("rule_ids", "MISSING_RULE", "ERROR", msg)
            elif "Semantic Duplicate" in msg:
                emit("test_case_title", "SEMANTIC_DUPLICATE", "WARNING", msg)
            elif msg == c.get("open_point"):
                emit(
                    "open_point",
                    "IMPLEMENTATION_DETAIL" if category == DETAIL else "OPTIONAL",
                    "INFO",
                    msg,
                )
            elif "chưa sửa được" in msg or "Review chưa hoàn tất" in msg:
                emit("review", "REVIEW_INCOMPLETE", "ERROR", msg)
            else:
                emit("open_point", "OBSERVATION", "WARNING", msg)
        issues = normalized(issues)
        severity = {x["severity"] for x in issues}
        rows[cid] = {
            "status": "Invalid"
            if "CRITICAL" in severity
            else "Need Review"
            if "ERROR" in severity
            else "Validated",
            "issues": issues,
            "point_type": category,
            "reasons": list(dict.fromkeys(x["description"] for x in issues)),
            "duplicate": kind,
            "other": other,
            "unsupported": bool(unsupported),
            "date_errors": dates_bad,
        }
    return rows


def partition(data, findings=()):
    flags = check(data, findings)
    keep = {
        k for k, v in flags.items() if not v["unsupported"] and v["status"] != "Invalid"
    }
    return dict(
        data,
        test_cases=[c for c in data["test_cases"] if c["test_case_id"] in keep],
        test_data=[x for x in data.get("test_data", []) if x["test_case_id"] in keep],
    ), flags
