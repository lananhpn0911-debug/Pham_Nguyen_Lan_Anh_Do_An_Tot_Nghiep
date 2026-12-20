import calendar
import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

ZONE = "Asia/Ho_Chi_Minh"


def today() -> date:
    return datetime.now(ZoneInfo(ZONE)).date()


def calendar_context(reference=None) -> dict:
    now = today()
    ref = date.fromisoformat(str(reference)) if reference else now
    last = ref.replace(day=calendar.monthrange(ref.year, ref.month)[1])
    end = ref.replace(month=12, day=31)
    leap = next(
        y
        for y in range(ref.year, ref.year + 10)
        if calendar.isleap(y) and date(y, 2, 29) >= ref
    )
    following = last + timedelta(days=1)
    anchors = {
        "NEXT_MONTH_END": following.replace(
            day=calendar.monthrange(following.year, following.month)[1]
        ),
        "REF": ref,
        "MONTH_END": last,
        "YEAR_END": end,
        "LEAP_DAY": date(leap, 2, 29),
    }
    return {
        "Date policy": "Only Reference Test Date anchors calculations. Current Date is metadata. Explicitly label simulated operations.",
        "Current Date": now.isoformat(),
        "Current Year": now.year,
        "Reference Test Date": ref.isoformat(),
        "Timezone": ZONE,
        "anchors": {k: v.isoformat() for k, v in anchors.items()},
        "offsets": {
            str(i): (ref + timedelta(days=i)).isoformat() for i in (-7, -1, 0, 1, 7, 30)
        },
    }


def resolve(text, ctx):
    """Resolve symbolic dates only in generated content, never in source documents."""

    def substitute(m):
        base = date.fromisoformat(ctx["anchors"][m[1]])
        offset = sum(int(part) for part in re.findall(r"[+-]\d+", m[2]))
        return (base + timedelta(days=offset)).isoformat()

    if isinstance(text, list):
        return [resolve(x, ctx) for x in text]
    if not isinstance(text, str):
        return text
    try:
        return re.sub(
            r"\{(REF|NEXT_MONTH_END|MONTH_END|YEAR_END|LEAP_DAY)((?:[+-]\d+)*)\}",
            substitute,
            text,
        )
    except OverflowError:
        raise ValueError("Date outside supported range") from None


def date_issues(case):
    fields = [
        case.get(k, "") for k in ("preconditions", "test_data", "expected_result")
    ] + case.get("test_steps", [])
    errors = []
    known = {}
    for text in fields:
        for match in re.finditer(
            r"\b(?:\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})\b", text
        ):
            raw = match[0]
            try:
                value = datetime.strptime(
                    raw, "%Y-%m-%d" if "-" in raw else "%d/%m/%Y"
                ).date()
            except ValueError:
                errors.append("Ngày không hợp lệ " + raw)
                continue
            prefix = text[: match.start()].casefold()
            label = re.search(
                r"(ngày kiểm thử|ngày tham chiếu|hạn trả hiện tại|hạn trả mới|reference test date|current due date|new due date|test date)\s*(?:là|is|:|=)?\s*$",
                prefix,
            )
            if label:
                key = label[1]
                if known.setdefault(key, value) != value:
                    errors.append("Ngày không nhất quán " + key)
                if (
                    key
                    in (
                        "ngày kiểm thử",
                        "ngày tham chiếu",
                        "reference test date",
                        "test date",
                    )
                    and case.get("reference_date")
                    and case["reference_date"] != value.isoformat()
                    and not re.search(
                        "lịch sử|historical|mô phỏng|simulat",
                        case.get("preconditions", ""),
                        re.IGNORECASE,
                    )
                ):
                    errors.append("Khác ngày tham chiếu, cần giải thích")
    return sorted(set(errors))


def duration_issues(case, rule):
    """Validate an explicit day increment against labeled base and end dates."""
    periods = set(
        re.findall(
            r"(?:cộng|thêm|plus|add)\s+(\d+)\s*(?:ngày|days?)", rule, re.IGNORECASE
        )
    )
    if len(periods) != 1:
        return []
    text = "\n".join(
        [
            case.get("test_data", ""),
            case.get("preconditions", ""),
            *case.get("test_steps", []),
            case.get("expected_result", ""),
        ]
    )

    def lookup(pattern):
        m = re.search(
            pattern + r"\s*(?:là|is|:|=)?\s*(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})",
            text,
            re.IGNORECASE,
        )
        if not m:
            return None
        try:
            return datetime.strptime(
                m[1], "%Y-%m-%d" if "-" in m[1] else "%d/%m/%Y"
            ).date()
        except ValueError:
            return None

    start = lookup(
        r"(?:hạn trả hiện tại|hạn hiện tại|current due date|start date|ngày bắt đầu)"
    )
    end = lookup(r"(?:hạn trả mới|hạn mới|new due date|end date|ngày kết thúc)")
    if start and end and (end - start).days != int(next(iter(periods))):
        return ["Khoảng ngày không khớp quy tắc"]
    return []


def increment(source):
    values = set(
        re.findall(
            r"(?:cộng|thêm|plus|add|\+)\s*(?:đúng\s*)?(\d+)\s*(?:ngày|days?)",
            source,
            re.IGNORECASE,
        )
    )
    return int(next(iter(values))) if len(values) == 1 else None
