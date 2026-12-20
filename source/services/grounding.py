"""Repair unambiguous links and remove unsupported ancillary assertions only on drafts."""

import re

from services.date_fields import isolate_periods
from services.issues import DETAIL, point_kind
from services.quality import check, clean, due, evidence, expected_date
from services.rule_checks import rules
from utils.date_utils import increment


def repair_local(data):
    docs = {d["name"]: d["content"] for d in data["documents"]}
    req = {r["requirement_id"]: r for r in data["requirements"]}
    log = []
    for c in data["test_cases"]:
        if (
            c["review_status"] != "Draft"
            or c["execution_status"] != "Not Run"
            or c.get("actual_result")
            or c.get("evidence")
        ):
            continue
        r = req.get(c["requirement_id"])
        if not evidence(r, docs):
            continue
        old = c.copy()
        c["test_case_title"] = c["test_case_title"].replace("không đã ", "chưa ")
        point = c.get("open_point", "")
        if point and point_kind(point) == DETAIL:
            c["test_steps"] = [
                re.sub(r"(?i)(mở|truy cập) màn hình ", r"\1 chức năng ", step)
                for step in c["test_steps"]
            ]
            c["open_point"] = (
                "Chi tiết giao diện và cách quan sát chưa được mô tả."
                if data.get("_options", {}).get("language", "Vietnamese")
                == "Vietnamese"
                else "Implementation details unspecified."
            )
        source = docs[r["source_document"]]
        parts = re.split(r";\s*|(?<=\.)\s+", c["expected_result"])
        if len(parts) > 1:
            retained = [parts[0]]
            for part in parts[1:]:
                if (
                    re.search(
                        r"phiên đăng nhập|vẫn (?:ở|chưa)|dữ liệu .*không thay đổi|session .*created|remains? on|thông báo|message",
                        part,
                        re.IGNORECASE,
                    )
                    and clean(part.rstrip(".")) not in clean(source)
                    and not any(
                        m in source for m in re.findall(r'[“"]([^”"]+)[”"]', part)
                    )
                ):
                    continue
                retained.append(part)
            if len(retained) < len(parts):
                c["expected_result"] = ". ".join(p.rstrip(".") for p in retained) + "."
        ids = [s.strip() for s in c.get("rule_ids", "").split(",") if s.strip()]
        own = rules(r)
        if not ids and len(own) == 1:
            ids.extend(own)
        base, end = due(c), expected_date(c)
        if base and end and end > base:
            days = (end - base).days
            matches = [
                key
                for other in req.values()
                if other["source_document"] == r["source_document"]
                and other["module"] == r["module"]
                and evidence(other, docs)
                and increment(other["source_reference"]) == days
                for key, rule in rules(other).items()
                if increment(rule) == days
            ]
            if len(matches) == 1:
                ids.extend(matches)
                if increment(point) == days and not re.search(
                    "hoặc|ngày nghỉ|ngoại lệ|holiday|except", point, re.IGNORECASE
                ):
                    c["open_point"] = ""
        c["rule_ids"] = ", ".join(dict.fromkeys(ids))
        changes = [k for k in c if c[k] != old.get(k)]
        if changes:
            log.append({"id": c["test_case_id"], "fields": changes})
    return log


def recover(data):
    before = check(data)
    adjustments = isolate_periods(data) + repair_calendar_inputs(data)
    local = repair_local(data)
    after = check(data)
    linked = {s["scenario_id"] for s in data["test_scenarios"]}
    recovered = [
        c["test_case_id"]
        for c in data["test_cases"]
        if c["scenario_id"] in linked
        and before[c["test_case_id"]]["status"] != "Validated"
        and after[c["test_case_id"]]["status"] == "Validated"
    ]
    return {
        "calendar_changes": adjustments,
        "local": local,
        "recovered": recovered,
        "initial_flags": before,
    }


def repair_calendar_inputs(data):
    """Rebind only synthetic dates of non-equality partitions, never a fixed SRS date."""
    from datetime import date, timedelta

    docs = {d["name"]: d["content"] for d in data["documents"]}
    req = {r["requirement_id"]: r for r in data["requirements"]}
    scenarios = {s["scenario_id"]: s for s in data["test_scenarios"]}
    changes = []
    for c in data["test_cases"]:
        if (
            c.get("review_status") != "Draft"
            or c.get("execution_status") != "Not Run"
            or c.get("evidence")
            or c.get("actual_result")
        ):
            continue
        s = scenarios.get(c["scenario_id"])
        r = req.get(c["requirement_id"])
        if not s or not evidence(r, docs) or not c.get("reference_date"):
            continue
        if (
            sum(row["scenario_id"] == s["scenario_id"] for row in data["test_cases"])
            != 1
        ):
            continue
        title = c["test_case_title"] + " " + s["scenario_name"]
        if re.search(
            r"đúng ngày|đúng hạn|hôm nay|bằng ngày|trùng ngày|on due|today|on the due|same day|null|rỗng|để trống|missing|thiếu|quá hạn (?:một|nhiều|\d+)",
            title + " " + c.get("open_point", ""),
            re.IGNORECASE,
        ):
            continue
        if not re.search(
            r"chưa quá hạn|not overdue|before (?:the )?due",
            c["preconditions"] + " " + s.get("condition", ""),
            re.IGNORECASE,
        ):
            continue
        base = due(c)
        ref = date.fromisoformat(c["reference_date"])
        raw = c["test_data"]
        if not re.search(
            r"(?im)^current_due_date: (?:null|" + ref.isoformat() + r")$", raw
        ):
            continue
        if base and base != ref:
            continue
        if ref.isoformat() in docs[r["source_document"]] or ref.isoformat() in title:
            continue
        if re.search(
            r"reference_date|ngày tham chiếu|ngày kiểm thử|test_date",
            raw + " " + c["preconditions"],
            re.IGNORECASE,
        ):
            continue
        periods = {
            increment(x["source_reference"])
            for x in req.values()
            if x["module"] == r["module"]
            and x["source_document"] == r["source_document"]
            and evidence(x, docs)
        } - {None}
        if len(periods) != 1:
            continue
        days = next(iter(periods))
        if not 0 < days < 366 or (date.max - ref).days < days + 65:
            continue
        unchanged = bool(
            re.search(
                "giữ nguyên|không thay đổi|unchanged",
                c["expected_result"],
                re.IGNORECASE,
            )
        )
        if not unchanged and (
            not base or expected_date(c) != ref + timedelta(days=days)
        ):
            continue
        if re.search(
            "cuối tháng|cuối năm|chuyển tháng|chuyển năm|year.end|month.end",
            title,
            re.IGNORECASE,
        ):
            continue
        new = next(
            (
                ref + timedelta(days=n)
                for n in range(1, 63)
                if (ref + timedelta(days=n)).month
                == (ref + timedelta(days=n + days)).month
            ),
            None,
        )
        if new is None:
            continue
        end = new if unchanged else new + timedelta(days=days)
        oldend = ref + timedelta(days=days)

        bindings = (
            ref.isoformat(),
            oldend.isoformat(),
            new.isoformat(),
            end.isoformat(),
            days,
        )

        def replace(text, values=bindings):
            old, was, start, finish, offset = values
            text = text.replace(old + "+" + str(offset), finish)
            return re.sub(
                re.escape(old) + "|" + re.escape(was),
                lambda m: start if m[0] == old else finish,
                text,
            )

        for row, keys in [
            (
                c,
                (
                    "preconditions",
                    "expected_result",
                    "test_data",
                    "automation_steps",
                    "automation_assertions",
                    "acceptance_steps",
                    "acceptance_criteria",
                ),
            ),
            (s, ("condition", "description")),
        ]:
            for key in keys:
                if row.get(key):
                    row[key] = replace(row[key])
        c["test_steps"] = [replace(step) for step in c["test_steps"]]
        c["test_data"] = (
            c["test_data"]
            .replace("current_due_date: null", "current_due_date: " + new.isoformat())
            .replace(
                "expected_new_due_date: null",
                "expected_new_due_date: " + end.isoformat(),
            )
        )
        if unchanged and not expected_date(c):
            c["expected_result"] = (
                c["expected_result"].rstrip(".") + " (" + end.isoformat() + ")."
            )
        changes.append(
            {
                "id": c["test_case_id"],
                "from": base.isoformat() if base else None,
                "date": new.isoformat(),
                "expected": end.isoformat(),
            }
        )
    return changes
