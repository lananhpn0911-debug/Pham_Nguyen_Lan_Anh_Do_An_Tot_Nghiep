"""Independent adjudication. No production gate, model or domain matching rules."""

import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETS = ("library", "ecommerce", "leave_management", "appointment_booking")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fingerprint(dataset):
    directory = ROOT / "datasets" / dataset
    return hashlib.sha256(
        "".join(p.name + digest(p) for p in sorted(directory.glob("*.md"))).encode()
    ).hexdigest()


def require_confirmation(dataset):
    path = ROOT / "confirmed" / (dataset + ".json")
    if not path.exists():
        raise ValueError("Bộ tham chiếu chưa được người dùng xác nhận.")
    entry = json.loads(path.read_text("utf8"))
    if (
        not entry.get("reviewer")
        or entry.get("approved") is not True
        or entry.get("sha256") != fingerprint(dataset)
    ):
        raise ValueError("Cần xác nhận đúng phiên bản dữ liệu.")
    return entry


def catalog(dataset):
    folder = ROOT / "datasets" / dataset
    result = {}
    for prefix, name in [
        ("R", "Requirements"),
        ("B", "Business Rules"),
        ("T", "Manual Test"),
        ("O", "Open Points"),
    ]:
        lines = (folder / (name + " Reference.md")).read_text("utf8").splitlines()
        rows = [
            [v.strip() for v in line.split("|")[1:-1]]
            for line in lines
            if re.match(r"^\| " + prefix + r"\d+ ", line)
        ]
        group = {row[0]: row for row in rows}
        if not rows or len(group) != len(rows):
            raise ValueError("Thiếu hoặc trùng ID tham chiếu")
        result[prefix] = group
    for row in result["T"].values():
        if (
            len(row) != 8
            or row[1] not in result["R"]
            or result["B"][row[2]][1] != row[1]
        ):
            raise ValueError("Sai liên kết tham chiếu")
    return result


def sheets(cases):
    fields = (
        "test_case_title",
        "preconditions",
        "test_data",
        "test_steps",
        "expected_result",
        "open_point",
    )
    output = {}
    for i, c in enumerate(cases, 1):
        output[f"C{i:03}"] = {
            "case": {f: c.get(f, "") for f in fields},
            "full": [],
            "partial": [],
            "requirements": [],
            "rules": [],
            "duplicate_of": "",
            "unsupported": None,
            "date_consistent": None,
            "valid": None,
            "accepted": None,
            "evidence": "",
        }
    return output


def score(rows, catalogue):
    covered = {k: set() for k in "TRB"}
    counts = {
        "duplicate": 0,
        "unsupported": 0,
        "valid": 0,
        "date_consistent": 0,
        "accepted": 0,
    }
    denominators = {k: 0 for k in counts}
    previous = set()
    for cid, r in rows.items():
        if not r["evidence"].strip():
            raise ValueError("Thiếu căn cứ " + cid)
        for key in ("unsupported", "valid", "date_consistent", "accepted"):
            v = r[key]
            if v is None and key in {"date_consistent", "accepted"}:
                continue
            if type(v) is not bool:
                raise ValueError("Thiếu nhãn " + cid)
            counts[key] += int(v)
            denominators[key] += 1
        if r["duplicate_of"] and r["duplicate_of"] not in previous:
            raise ValueError("Sai cặp trùng")
        previous.add(cid)
        counts["duplicate"] += bool(r["duplicate_of"])
        denominators["duplicate"] += 1
        if set(r["partial"]) & set(r["full"]):
            raise ValueError("Trùng nhãn")
        if r["valid"] and (r["unsupported"] or r["date_consistent"] is False):
            raise ValueError("Nhãn mâu thuẫn")
        for field, kind in [
            ("full", "T"),
            ("partial", "T"),
            ("requirements", "R"),
            ("rules", "B"),
        ]:
            if set(r[field]) - catalogue[kind].keys():
                raise ValueError("Sai ID " + cid)
            if field != "partial" and r["valid"] and not r["duplicate_of"]:
                covered[kind].update(r[field])

    def rate(n, d):
        return {"numerator": n, "denominator": d, "rate": n / d if d else None}

    return {
        **{k: rate(v, denominators[k]) for k, v in counts.items()},
        **{k: rate(len(v), len(catalogue[k])) for k, v in covered.items()},
    }


def adjudicate(folder):
    meta = json.loads((folder / "metadata.json").read_text("utf8"))
    name = meta["dataset"]
    approval = require_confirmation(name)
    if meta["dataset_hash"] != approval["sha256"] or meta["status"] != "completed":
        raise ValueError("Lần chạy không hợp lệ")
    cases = json.loads((folder / "processed.json").read_text("utf8"))
    expected = sheets(cases)
    review = json.loads((folder / "review.json").read_text("utf8"))
    if (
        not review["reviewer"].strip()
        or not expected
        or review["rows"].keys() != expected.keys()
    ):
        raise ValueError("Chưa đủ ca hoặc thiếu người chấm")
    if any(review["rows"][k]["case"] != v["case"] for k, v in expected.items()):
        raise ValueError("Không sửa nội dung ca khi chấm")
    result = score({k: review["rows"][k] for k in expected}, catalog(name))
    with (folder / "evaluation.json").open("x", encoding="utf8") as f:
        json.dump(
            {
                "run_id": meta["run_id"],
                "reviewer": review["reviewer"],
                "metrics": result,
                "review_hash": digest(folder / "review.json"),
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
