# Quy tắc · Quản lý nghỉ phép

**DỰ THẢO ĐÃ RÀ SOÁT · Chờ người dùng xác nhận.**

| ID | Yêu cầu | Điều kiện và hành vi |
|---|---|---|
| B01 | R01 | Nhân viên gửi đơn cho chính mình. Nếu hợp lệ, hệ thống tạo đơn Chờ duyệt và chưa trừ ngày phép. |
| B02 | R02 | Ngày bắt đầu phải từ hôm nay, ngày kết thúc không trước ngày bắt đầu. Tính mọi ngày lịch kể cả hai đầu. Sai khoảng ngày thì không tạo đơn. |
| B03 | R03 | Nếu số ngày xin nghỉ vượt số ngày phép còn lại, từ chối tạo đơn. Nếu bằng số dư, vẫn cho gửi. |
| B04 | R04 | Chỉ quản lý trực tiếp được phê duyệt đơn Chờ duyệt. Khi duyệt, đơn chuyển thành Đã duyệt và trừ đúng số ngày đã xin một lần. Thao tác không có quyền hoặc sai trạng thái không làm thay đổi đơn và số dư. |
| B05 | R05 | Chỉ quản lý trực tiếp được từ chối đơn Chờ duyệt. Đơn bị từ chối chuyển thành Từ chối, số dư giữ nguyên. Người không có quyền không thể đổi trạng thái. |
| B06 | R06 | Chỉ người gửi được hủy đơn Chờ duyệt. Khi hủy, đơn chuyển thành Đã hủy, số dư giữ nguyên. Sai người hoặc sai trạng thái thì từ chối và giữ nguyên dữ liệu. |
