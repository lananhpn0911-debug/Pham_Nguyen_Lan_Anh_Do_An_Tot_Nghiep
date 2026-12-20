# Kiến trúc Windows Desktop

main.py khởi tạo QApplication, nhận diện AppUserModelID, icon, QSS và SQLite. Login là QDialog. Window là QMainWindow chứa sidebar, bộ chọn dự án, QStackedWidget và QStatusBar. Khi đăng xuất, cửa sổ hiện tại đóng và vòng điều phối quay lại Login.

| Lớp | Thành phần |
|---|---|
| Trình bày | ui/windows.py, pages.py, ui/generation.py, records.py, options.py, widgets.py |
| Tác vụ | ui/jobs.py dùng QThread, Signal, threading.Event. Mỗi cửa sổ chỉ có một tác vụ nền đang chạy |
| Điều phối | services/generation.py, services/desktop.py, core/agent.py, core/stages.py |
| Miền | models/records.py, core/validators.py, services/conditions.py, quality.py, services/rule_checks.py, grounding.py |
| Hạ tầng | core/ai_client.py, database/connection.py, repository.py, config/settings.py |
| Xuất file | services/export_service.py, manual_export.py và samples/templates |
| Kiểm thử | tests, evaluation cho fixture đối chiếu ngoại tuyến |

Trạng thái UID, PID, bản xem trước và review nằm trên đối tượng Window. Các widget tạo snapshot trước khi chuyển cho worker. Worker trả tiến trình và thông báo hoàn tất qua signal. Kết nối SQLite được tạo bên trong lời gọi repository, không truyền kết nối giữa các thread. Chỉ commit thay đổi chính sau validation. Tác vụ xuất dùng tệp tạm cùng thư mục và thay thế sau khi ghi thành công.

## Giao diện

Giữ Qt Widgets và kiểu Fusion. Dùng assets/desktop.qss cho màu, trạng thái và khoảng cách. Tách điều khiển sinh dữ liệu khỏi điều hướng. Khi chuyển trang, giải phóng widget cũ. Đăng nhập và kiểm tra chất lượng từ 30 ca chưa có cờ đánh giá chạy trong worker. Chỉ luồng giao diện được cập nhật widget.
