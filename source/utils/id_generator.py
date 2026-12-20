import re
import unicodedata


def module_code(case: dict) -> str:
    name = case.get("module_code") or case["module"]
    plain = unicodedata.normalize("NFKD", name.upper().replace("Đ", "D"))
    words = re.findall(
        "[A-Z0-9]+", "".join(c for c in plain if not unicodedata.combining(c))
    )
    return (words[0] if len(words) == 1 else "".join(w[0] for w in words))[:8] or "MOD"


def allocate(cases, existing=()):
    """Allocate globally increasing case numbers, without renumbering saved records."""
    codes = {}
    seq = 0
    for row in existing:
        codes.setdefault(row["module"].casefold(), module_code(row))
        found = re.fullmatch(r"MAN-[A-Z0-9]+-(\d+)", row["test_case_id"])
        seq = max(seq, int(found[1]) if found else 0)
    for row in cases:
        name = row["module"].casefold()
        if name not in codes:
            base = module_code(row)
            code = base
            suffix = 1
            while code in codes.values():
                suffix += 1
                code = f"{base}{suffix}"
            codes[name] = code
        row["module_code"] = codes[name]
        seq += 1
        row["test_case_id"] = f"MAN-{codes[name]}-{seq:04d}"


def display_cases(rows):
    copies = [r.copy() for r in rows]
    legacy = [
        r
        for r in copies
        if not re.fullmatch(r"MAN-[A-Z0-9]+-\d{4,}", r["test_case_id"])
    ]
    allocate(legacy, [r for r in copies if r not in legacy])
    return copies


def variants(c):
    manual = c["test_case_id"]
    _, code, num = manual.split("-")
    auto = (
        bool(c.get("automation_steps", "").strip())
        and c["automation_steps"].strip() != "\n".join(c["test_steps"]).strip()
    )
    uat = (
        all(
            c.get(k, "").strip()
            for k in ("acceptance_scenario", "acceptance_steps", "acceptance_criteria")
        )
        and c["acceptance_steps"].strip() != "\n".join(c["test_steps"]).strip()
    )
    return (
        manual,
        f"AUTO-{code}-{num}" if auto else "",
        f"UAT-{code}-{int(num):03d}" if uat else "",
    )
