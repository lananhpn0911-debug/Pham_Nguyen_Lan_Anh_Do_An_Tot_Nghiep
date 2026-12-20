"""Post-generation library benchmark only. Production code never imports this file."""

import re
from datetime import date

from services.quality import clean, due, expected_date


def describe(c):
    title = clean(c["test_case_title"])
    setup = clean(c["preconditions"] + " " + c["test_data"])
    expected = clean(c["expected_result"])
    if "đăng nhập" in title or (
        "gia hạn" not in title and re.search("email|mật khẩu", title)
    ):
        if re.search("thiếu|trống|rỗng|không nhập|bỏ qua", title):
            empty = []
            for field in ("email", "mật khẩu"):
                if re.search(
                    r"(?:thiếu|trống|rỗng|không nhập|bỏ trống) (?:trường )?"
                    + field
                    + "|"
                    + field
                    + r" (?:bị |để )?(?:trống|rỗng)|"
                    + field
                    + r': (?:để trống|""|rỗng)',
                    title,
                ) or re.search(field + r': (?:để trống|""|rỗng)', setup):
                    empty.append(field)
            if re.search(
                "cả (?:hai|email)|đồng thời|email và mật khẩu (?:đều )?(?:trống|rỗng)",
                title,
            ):
                empty = ["email", "mật khẩu"]
            return (
                "required",
                "+".join(empty),
                "blocked"
                if re.search(
                    r"không .{0,28}gửi|chặn gửi|bị chặn|không thể gửi", expected
                )
                else "",
            )
        if re.search(
            "sai|chưa đăng ký|không tồn tại|không đúng|không chính xác|không hợp lệ",
            title,
        ):
            return (
                "invalid",
                "unknown"
                if re.search(
                    "chưa đăng ký|không tồn tại|chưa được đăng ký|không đăng ký",
                    title + " " + setup,
                )
                else "password",
                "error" if "thông tin đăng nhập không đúng" in expected else "",
            )
        return (
            "login",
            "valid",
            "loans" if re.search("danh sách.*mượn", expected) else "",
        )
    base = due(c)
    end = expected_date(c)
    refused = bool(
        re.search("từ chối|không (?:cho|thể|được|chấp nhận)|thất bại", expected)
    )
    result = "denied" if refused else "extended" if end and base and end > base else ""
    if "đặt trước" in title and "không có" not in title:
        return (
            "reservation",
            "another" if "khác" in title + " " + setup else "",
            result,
        )
    if re.search(
        "lần thứ hai|lần hai|lần 2|đã (?:từng )?(?:được )?gia hạn (?:một|1) lần|đã (?:được )?gia hạn trước|đã từng gia hạn|vượt.*lần",
        title,
    ):
        return ("limit", "repeat", result)
    if base and c.get("reference_date"):
        diff = (date.fromisoformat(c["reference_date"]) - base).days
        if diff > 0:
            return ("overdue", "one" if diff == 1 else "many", result)
        if (
            end
            and end > base
            and "lần đầu" in title
            or end
            and end > base
            and "chưa từng" in title
        ):
            return ("first", "eligible", result)
        if end and end.year != base.year:
            return ("calendar", "year", result)
        if end and end.month != base.month:
            return ("calendar", "month", result)
    return ("first", "eligible" if base and not refused else "", result)
