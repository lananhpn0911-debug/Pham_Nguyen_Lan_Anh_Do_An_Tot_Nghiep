"""Curated acceptance fixture for sample_srs.md only. No model calls or production data."""

import re
from datetime import date, timedelta
from io import BytesIO

from openpyxl import load_workbook

from config.settings import ROOT
from core.validators import validate
from models.records import MODELS
from services.coverage_service import audit
from services.document_service import extract
from services.export_service import workbook
from utils.id_generator import allocate

REFERENCE = date(2026, 12, 18)


def sample():
    source = ROOT / "samples/sample_srs.md"
    text = extract(source.name, source.read_bytes())
    data = {k: [] for k in MODELS}
    data["documents"] = [{"name": source.name, "content": text}]
    r, s, c, d = (
        data[k] for k in ["requirements", "test_scenarios", "test_cases", "test_data"]
    )

    def requirement(key, name, quote, rule):
        assert quote in text
        r.append(
            {
                "requirement_id": key,
                "requirement_name": name,
                "description": rule,
                "requirement_type": "Functional",
                "module": "Đăng nhập" if key.startswith("A") else "Gia hạn sách",
                "actor": "Bạn đọc",
                "business_rules": rule,
                "acceptance_criteria": rule,
                "priority": "High",
                "source_document": source.name,
                "source_reference": quote,
                "conditions": name,
            }
        )

    requirement(
        "A1",
        "Xác thực thành công",
        "Khi thông tin chính xác, hiển thị danh sách sách đang mượn.",
        "Hiển thị danh sách sách đang mượn của bạn đọc.",
    )
    requirement(
        "A2",
        "Từ chối thông tin sai",
        "Nếu sai, hiển thị “Thông tin đăng nhập không đúng”.",
        "Hiển thị “Thông tin đăng nhập không đúng” khi thông tin sai.",
    )
    requirement(
        "A3",
        "Trường bắt buộc",
        "Không cho gửi nếu thiếu email hoặc mật khẩu.",
        "Thiếu email hoặc mật khẩu thì không gửi yêu cầu.",
    )
    requirement(
        "R1",
        "Điều kiện gia hạn",
        "Bạn đọc được gia hạn một lần cho mỗi lượt mượn chưa quá hạn.",
        "Cho gia hạn lần đầu nếu chưa quá hạn và không có người khác đặt trước.",
    )
    requirement(
        "R2",
        "Giới hạn số lần",
        "gia hạn một lần cho mỗi lượt mượn",
        "Không cho phép gia hạn lần thứ hai.",
    )
    requirement(
        "R3",
        "Tính hạn trả",
        "Hạn trả mới bằng hạn hiện tại cộng 7 ngày.",
        "Hạn trả mới bằng hạn hiện tại cộng 7 ngày.",
    )
    requirement(
        "R4", "Quá hạn", "Từ chối gia hạn khi đã quá hạn", "Từ chối khi quá hạn."
    )
    requirement(
        "R5",
        "Đã có người đặt trước",
        "có bạn đọc khác đặt trước",
        "Từ chối nếu bạn đọc khác đặt trước.",
    )

    def add(rid, objective, setup, steps, values, expected, kind, auto, journey=None):
        req = next(x for x in r if x["requirement_id"] == rid)
        login = rid.startswith("A")
        sid = "SC-" + rid
        if not any(x["scenario_id"] == sid for x in s):
            s.append(
                {
                    "scenario_id": sid,
                    "requirement_id": rid,
                    "module": req["module"],
                    "scenario_name": req["requirement_name"],
                    "description": req["description"],
                    "priority": "High",
                    "scenario_type": kind,
                    "condition": req["conditions"],
                    "technique": {
                        "Boundary": "Boundary Value Analysis",
                        "Negative": "Equivalence Partitioning",
                        "Business Rule": "Decision Table Testing",
                        "Positive": "Use Case Testing",
                    }[kind],
                }
            )
        case = {
            "test_case_id": "pending",
            "scenario_id": sid,
            "requirement_id": rid,
            "module": req["module"],
            "module_code": "AUTH" if login else "REN",
            "actor": "Bạn đọc",
            "test_case_title": "Kiểm tra " + objective,
            "preconditions": setup,
            "test_steps": steps,
            "test_data": values,
            "expected_result": expected,
            "priority": "High",
            "test_type": ("Functional" if kind == "Positive" else kind) + " Test",
            "reference_date": REFERENCE.isoformat(),
            "rule_ids": rid + ".BR1",
        }
        if auto:
            case.update(automation_steps=auto, automation_assertions=expected)
        if journey:
            case.update(
                acceptance_scenario=journey[0],
                acceptance_steps=journey[1],
                acceptance_criteria=journey[2],
            )
        c.append(case)

    email = "bandoc@example.org"
    password = "Demo!481"
    for rid, title, user, pwd in [
        ("A1", "đăng nhập với thông tin đúng", email, password),
        ("A2", "đăng nhập với mật khẩu sai", email, "Demo!482"),
        ("A2", "đăng nhập với email chưa đăng ký", "khach@example.org", password),
        ("A3", "thiếu email", "", password),
        ("A3", "thiếu mật khẩu", email, ""),
        ("A3", "thiếu cả email và mật khẩu", "", ""),
    ]:
        setup = f"Bạn đọc chưa đăng nhập. Tài khoản {email} dùng mật khẩu {password} và đang mượn hai sách B01, B02."
        if user and user != email:
            setup += f" Email {user} chưa đăng ký."
        expected = {
            "A1": "Danh sách đang mượn hiển thị đúng B01 và B02.",
            "A2": "Hiển thị “Thông tin đăng nhập không đúng”. Bạn đọc vẫn chưa đăng nhập.",
            "A3": "Biểu mẫu không gửi yêu cầu đăng nhập. Bạn đọc vẫn chưa đăng nhập.",
        }[rid]
        steps = [
            "Mở chức năng đăng nhập.",
            f"Nhập email {user}." if user else "Để trống email.",
            f"Nhập mật khẩu {pwd}." if pwd else "Để trống mật khẩu.",
            "Thử gửi thông tin đăng nhập.",
            {
                "A1": "Đối chiếu các mã sách với danh sách đang mượn.",
                "A2": "Đọc thông báo và kiểm tra trạng thái đăng nhập.",
                "A3": "Kiểm tra có yêu cầu đăng nhập nào được gửi hay không.",
            }[rid],
        ]
        journey = (
            (
                "Bạn đọc tra cứu sách đang mượn",
                "Đăng nhập bằng tài khoản đã chuẩn bị.\nĐối chiếu danh sách với phiếu mượn.",
                "Bạn đọc xem đủ hai sách B01 và B02, không thấy sách ngoài phiếu mượn.",
            )
            if rid == "A1"
            else None
        )
        add(
            rid,
            title,
            setup,
            steps,
            f"Email: {user or 'để trống'}\nMật khẩu: {pwd or 'để trống'}",
            expected,
            "Positive" if rid == "A1" else "Negative",
            f"Tạo phiên sạch với dữ liệu tài khoản đã chuẩn bị.\nThiết lập email “{user}” và mật khẩu “{pwd}”.\nTheo dõi yêu cầu xác thực và thử gửi biểu mẫu.\n"
            + {
                "A1": "Chờ danh sách và so sánh tập mã với B01, B02.",
                "A2": "Chờ thông báo và so khớp nội dung với SRS.",
                "A3": "Xác minh số yêu cầu xác thực bằng 0 sau khi xử lý biểu mẫu.",
            }[rid]
            + "\nĐóng phiên và xóa tài khoản thử.",
            journey,
        )
    day = timedelta(days=1)
    for rid, title, due, kind in [
        ("R1", "gia hạn lần đầu", REFERENCE + 3 * day, "Positive"),
        ("R2", "gia hạn lần thứ hai", REFERENCE + 3 * day, "Business Rule"),
        ("R4", "gia hạn khi quá hạn một ngày", REFERENCE - day, "Boundary"),
        ("R4", "gia hạn khi quá hạn năm ngày", REFERENCE - 5 * day, "Boundary"),
        (
            "R5",
            "gia hạn khi bạn đọc khác đã đặt trước",
            REFERENCE + 4 * day,
            "Business Rule",
        ),
        (
            "R3",
            "tính hạn trả qua tháng",
            REFERENCE.replace(month=1, year=REFERENCE.year + 1, day=28),
            "Boundary",
        ),
        ("R3", "tính hạn trả qua năm", REFERENCE + 10 * day, "Boundary"),
    ]:
        allowed = rid in {"R1", "R3"}
        new = due + 7 * day if allowed else due
        code = f"LM-{len(c) + 1:02d}"
        used = int(rid == "R2")
        reservation = "BD02" if rid == "R5" else "Không có"
        setup = f"Đặt ngày mô phỏng là {REFERENCE:%d/%m/%Y}. BD01 đã đăng nhập và đang mượn sách theo phiếu {code}. Số lần đã gia hạn: {used}. Người đặt trước: {reservation}."
        values = f"Lượt mượn: {code}\nNgày kiểm thử: {REFERENCE:%d/%m/%Y}\nHạn trả hiện tại: {due:%d/%m/%Y}\nSố lần đã gia hạn: {used}\nNgười đặt trước: {reservation}"
        expected = (
            f"Gia hạn thành công. Hạn trả mới: {new:%d/%m/%Y}. Ngày này vẫn hiển thị khi mở lại phiếu."
            if allowed
            else f"Từ chối gia hạn. Hạn trả vẫn là {due:%d/%m/%Y} khi mở lại phiếu."
        )
        journey = (
            (
                "Bạn đọc muốn mượn thêm bảy ngày",
                "Xem ngày trả trên phiếu mượn.\nYêu cầu gia hạn và mở lại danh sách sách đang mượn.",
                f"Phiếu {code} ghi ngày trả {new:%d/%m/%Y}, muộn hơn hạn cũ đúng bảy ngày.",
            )
            if rid == "R1"
            else None
        )
        add(
            rid,
            title,
            setup,
            [
                "Mở danh sách sách đang mượn.",
                f"Đối chiếu phiếu {code} với hạn trả {due:%d/%m/%Y}.",
                "Thử gia hạn lượt mượn này.",
                "Tải lại danh sách và kiểm tra hạn trả trên phiếu.",
            ],
            values,
            expected,
            kind,
            f"Tạo phiếu {code} và thiết lập thời gian theo Test Data.\nDùng phiên BD01 để thử gia hạn phiếu.\nChờ thao tác kết thúc và đọc lại phiếu.\nSo sánh hạn trả với {new:%d/%m/%Y}.\nXóa phiếu thử và khôi phục đồng hồ."
            if rid != "R1"
            else "",
            journey,
        )
    allocate(c)
    for case in c:
        for field in case["test_data"].splitlines():
            name, value = field.split(": ", 1)
            category = (
                "Date and Time Data"
                if re.fullmatch(r"\d{2}/\d{2}/\d{4}", value)
                else "Empty Data"
                if value == "để trống"
                else "Invalid Data"
                if value in {"Demo!482", "khach@example.org"}
                else "Valid Data"
            )
            d.append(
                {
                    "data_id": f"D{len(d) + 1}",
                    "test_case_id": case["test_case_id"],
                    "category": category,
                    "field_name": name,
                    "value": "" if category == "Empty Data" else value,
                    "expected_result": case["expected_result"],
                }
            )
    data["test_plans"] = [
        {
            "introduction": "Cổng thư viện. Bộ kiểm thử hồi quy theo SRS mẫu.",
            "test_objectives": "Xác minh đăng nhập và các quy tắc gia hạn.",
            "in_scope": "Xác thực, dữ liệu bắt buộc, điều kiện và ngày trả.",
            "out_of_scope": "Proposed: hiệu năng và tích hợp ngoài.",
            "test_strategy": "Proposed: phân lớp đầu vào và kiểm tra các mốc thời gian với đồng hồ mô phỏng.",
            "test_types": "Functional, Negative, Boundary, Business Rule",
            "test_environment": "Proposed: môi trường cô lập có thể đặt ngày kiểm thử.",
            "entry_criteria": "Proposed: chuẩn bị tài khoản và phiếu mượn giả lập.",
            "exit_criteria": "Proposed: đối chiếu đủ quy tắc và xử lý các lỗi chặn.",
            "risks": "Đồng hồ máy chủ có thể khác ngày mô phỏng. Đồng bộ trước khi chạy và khôi phục sau mỗi ca.",
            "assumptions": "Need Confirmation: cách thiết lập thời gian trên môi trường kiểm thử.",
            "open_points": "Need Confirmation: thời điểm chuyển sang quá hạn trong ngày trả và cách xử lý chuỗi toàn khoảng trắng.",
        }
    ]
    for key in MODELS:
        data[key] = validate(key, data[key], data)
    return data


def test_library_regression():
    data = sample()
    result = audit(data)
    assert (
        not result["missing"] and not result["missing_rules"] and not result["issues"]
    )
    cases = data["test_cases"]
    assert all(
        any(token in c["test_case_title"] for c in cases)
        for token in [
            "thông tin đúng",
            "mật khẩu sai",
            "chưa đăng ký",
            "thiếu email",
            "thiếu mật khẩu",
            "thiếu cả",
            "lần đầu",
            "lần thứ hai",
            "quá hạn",
            "đặt trước",
            "qua tháng",
            "qua năm",
        ]
    )
    assert any(
        "28/12/2026" in c["test_data"] and "04/01/2027" in c["expected_result"]
        for c in cases
    )
    book = load_workbook(
        BytesIO(workbook(data, "Full Project", "Cổng thư viện", REFERENCE))
    )
    assert book["01_Manual_Test"].max_row == len(cases) + 1
    for name in ["02_Auto_Test", "03_UAT"]:
        assert (
            0
            < len(list(book[name].values)[6 if name == "03_UAT" else 1 :])
            < len(cases)
        )
    assert all(
        r[15] == "Not Run" and not r[14]
        for r in list(book["01_Manual_Test"].values)[1:]
    )


if __name__ == "__main__":
    dest = ROOT / "outputs/01a2881b-29d2-70b0-957d-f4d8fbc38986/QA"
    dest.mkdir(parents=True, exist_ok=True)
    for option in ["Full Project", "Test Suite"]:
        (dest / (option + ".xlsx")).write_bytes(
            workbook(sample(), option, "Cổng thư viện", REFERENCE)
        )
