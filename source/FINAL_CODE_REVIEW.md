# TestGen AI V2.0 – Rà soát Windows Desktop

## Phạm vi và kết quả

| Chỉ số | Bản lưu | Bản sạch |
|---|---:|---:|
| File production | 78 | 81 |
| Thư mục con | 11 | 11 |
| Dòng Python kể cả dòng trống | 6.262 | 6.425 |
| Byte Python | 226.202 | 230.953 |
| Byte production gồm tài nguyên | 289.639 | 294.406 |
| Dependency trực tiếp chạy + phát triển | 10 + 4 | 10 + 4 |
| Lỗi Ruff | 0 | 0 |
| Ruff format | 84/84 | 88/88 |
| pytest | 103/103 | 116/116 |
| GUI dùng fixture window hoặc qtbot | 9/9 | 12/12 |
| EXE | Có bản cũ | Build lại, mở 2/2 |

Đếm main.py, ui, config, core, models, services, database, utils, assets, prompts, samples, VERSION, .env.example, requirements.txt, spec và iss. Loại cache, môi trường, test, hồ sơ thực nghiệm, tài liệu, dữ liệu người dùng và build. Ba module tách ra làm tăng số file. Không bỏ dependency trực tiếp. Ghim phiên bản đã kiểm thử, gồm openai 3.74.1 do ràng buộc cũ chỉ cho phép 2.x.

## 16 nhóm vấn đề đã xử lý trong mã nguồn

1. Tách các bước gọi AI khỏi điều phối trong core/stages.py.
2. Tách luật chung sang services/rule_checks.py và xử lý ngày sang utils để bỏ import vòng.
3. Tách giao diện sinh dữ liệu sang ui/generation.py, tách widget dùng chung khỏi phụ thuộc ngược.
4. Giảm tuần tự hóa lặp khi chia lô và thử lại schema, giữ ranh giới lô.
5. Lập chỉ mục dữ liệu kiểm tra trùng và tính ngày kỳ vọng một lần mỗi ca.
6. Kiểm tra cấu trúc phản hồi Automation và UAT lồng nhau.
7. Phát hiện phản hồi review thiếu trường kết quả thay vì coi như không có lỗi.
8. Kiểm tra chuỗi giống khóa trong dữ liệu và chỉ dẫn trước khi gửi. Tránh đưa dữ liệu lỗi validation thô ra giao diện.
9. Đóng client và dọn khóa tạm kể cả khi hủy hoặc lỗi.
10. Kiểm tra schema, tính toàn vẹn SQLite trên bản tạm trước khi nhập, bảo vệ đích đã có tài khoản.
11. Giới hạn đọc tệp đầu vào và kiểm tra hủy sau phân tích.
12. Giới hạn truy vấn lịch sử dashboard và giảm ghi lại bản ghi không đổi.
13. Đưa xác thực và nhập dữ liệu sang worker, ngăn gửi đăng nhập lặp.
14. Đưa kiểm tra chất lượng lô lớn chưa có cờ sang worker.
15. Giảm dựng trang và truy vấn thừa, tránh tạo chuỗi tìm kiếm khi không dùng.
16. Giải phóng dialog và kết quả tác vụ, phối hợp đóng cửa sổ khi còn worker.

Giữ Qt Widgets, schema nghiệp vụ, template, quy tắc chấm và cấu hình AI. Các phản hồi sai cấu trúc có thể bị từ chối sớm hơn. Chưa đo mức tăng tốc trên dữ liệu thật.

## Dọn dẹp

Di chuyển 1 ZIP bản cũ từ releases sang ../Archive-V20/TestGenAI-V2.0-Windows-Desktop.zip. Đã đối chiếu 78 file production ban đầu với bản lưu. Xóa 1.190 file dư gồm 1.088 file dist/TestGenAI cũ đã đối chiếu và thay thế, 79 file trong __pycache__ và .ruff_cache, 19 ảnh releases/Desktop/01_Login.png đến 19_Wide.png cùng 4 file docs/CLEANUP_REPORT.md, SYSTEM_TEST_REPORT.md, REFACTOR_REPORT.md, UI_DESIGN_GUIDE.md. Ảnh và tài liệu cũ còn trong ZIP lưu trữ. Hướng dẫn giao diện nằm trong ARCHITECTURE.md. Số xóa tính theo thao tác dọn, không phải chênh lệch số file production.

Giữ .desktop, .venv, SQLite và bản sao chưa rõ nhu cầu phục hồi, cấu hình cục bộ, hồ sơ V1.3 trong Archive-V13. Bốn bộ tham chiếu còn 13, 19, 19, 21 ca. Không ghi lại 24 lượt lịch sử, gồm một lượt lỗi và 450 ca đánh giá có AI hỗ trợ. Không đưa hồ sơ riêng vào gói phần mềm.

## Xác minh và giới hạn

- Windows x64, Python 3.13.3. Kiểm tra cú pháp, import 41 module production trong môi trường sạch. uv pip check đạt ở môi trường chạy sạch 38 gói và môi trường phát triển 52 gói.
- Sau dọn dẹp, pytest 116 bài trong 10,72 giây. Có 13 bài bổ sung. Kiểm tra cửa sổ Qt thật qua pytest-qt, chuyển trang, tài khoản, dự án, tải tài liệu, sinh bằng mock, hủy, lưu và dùng lại khóa, xuất và đọc Excel. Không gọi Live API.
- PyInstaller onedir, PE GUI, đối chiếu icon và template. Mở EXE trực tiếp hai lần bằng tiến trình tự động với LOCALAPPDATA riêng trước khi chuyển vào dist. Cả hai lần hiện đăng nhập, thoát mã 0 và SQLite integrity_check trả ok. Không thấy tiến trình con hoặc kết nối INET tại thời điểm đo.
- Chưa nhấp đúp thủ công bằng Explorer, chưa kiểm tra mọi thao tác trong EXE trên máy Windows thứ hai, chưa build bộ cài Inno Setup. Kiểm tra lưu cấu hình trong test Qt. Không đánh giá chất lượng đầu ra AI thật. Windows từ chối đọc .pytest_cache nên giữ nguyên quyền và loại khỏi ZIP.
- Giải nén toàn bộ, đọc source/README.md. SHA256SUMS.txt liệt kê từng file ngoài chính danh sách này.
