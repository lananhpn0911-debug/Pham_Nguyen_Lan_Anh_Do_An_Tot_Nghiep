"""Re-validate a generated draft using its own frozen candidates, never another run."""

from services.date_fields import isolate_periods
from services.quality import due, expected_date, partition


def validate_final(data, quality):
    report = quality["review"]
    # Only structured issues and explicitly classified findings affect the gate.
    # Keep free-form observations (including praise and repeats) in the review log.
    findings = [
        note
        for note in report["findings"]
        if not report.get("issues")
        or any(
            k in note
            for k in ("Unsupported Case", "Semantic Duplicate", "Exact Duplicate")
        )
    ]
    quality.setdefault("calendar_changes", []).extend(isolate_periods(data))
    final, flags = partition(data, findings)
    from services.issues import merge

    merge(flags, report.get("issues", []))
    semantic_proposals(final, flags, report["findings"])
    for cid, f in flags.items():
        if f["status"] == "Validated" and any(
            "chưa sửa được" in s
            for s in quality.get("flags", {}).get(cid, {}).get("reasons", [])
        ):
            f["status"] = "Need Review"
            f["reasons"].append("Vòng sửa chưa giải quyết hết các nhận xét")
    quality.update(
        flags=flags,
        suggested=[c for c in data["test_cases"] if c not in final["test_cases"]],
    )
    return final, quality


def semantic_proposals(data, flags, notes):
    """AI proposals are advisory. Do not merge independent calendar partitions."""
    import re
    from itertools import combinations

    for note in notes:
        if not re.search(r"trùng ngữ nghĩa|semantic duplicate", note, re.IGNORECASE):
            continue
        linked = [c for c in data["test_cases"] if c["test_case_id"] in note]
        for a, b in combinations(linked, 2):
            if (
                a["module"] != b["module"]
                or due(a) != due(b)
                or expected_date(a) != expected_date(b)
            ):
                continue
            k = b["test_case_id"]
            f = flags[k]
            if f["duplicate"] == "Exact Duplicate":
                continue
            message = (
                "AI đề xuất xem xét trùng mục tiêu với "
                + a["test_case_id"]
                + ". Giữ riêng để xác nhận quy tắc."
            )
            f.update(
                duplicate="Semantic Duplicate",
                other=a["test_case_id"],
            )
            if message not in f["reasons"]:
                f["reasons"].append(message)
