# Yêu cầu · Đặt lịch khám

**DỰ THẢO · Chờ người dùng xác nhận.**

| ID | Mục tiêu | Trích nguyên văn |
|---|---|---|
| R01 | Chọn khung | Người đặt chọn khung giờ của một bác sĩ. Mỗi khung có sức chứa một lịch. Chỉ cho chọn khung còn trống có giờ bắt đầu sau thời điểm hiện tại theo giờ Việt Nam. Chọn chưa giữ chỗ. |
| R02 | Xác nhận đặt | Khi xác nhận, hệ thống kiểm tra lại khung. Nếu khung vẫn trống và chưa bắt đầu, tạo một lịch Đã đặt và đánh dấu khung Bận. Nếu không, từ chối và không tạo lịch. |
| R03 | Đổi lịch | Chỉ đổi lịch Đã đặt chưa bắt đầu sang khung khác còn trống trong tương lai của cùng bác sĩ. Đổi thành công thì giữ trạng thái Đã đặt, giải phóng khung cũ và đánh dấu khung mới Bận. Nếu không đạt điều kiện, giữ nguyên lịch và cả hai khung. |
| R04 | Hủy lịch | Người đặt chỉ được hủy lịch Đã đặt trước giờ bắt đầu. Khi hủy, chuyển lịch thành Đã hủy và giải phóng khung. Các yêu cầu hủy khác bị từ chối và không thay đổi dữ liệu. |
| R05 | Hoàn tất | Nhân viên chuyển lịch Đã đặt sang Hoàn tất từ giờ bắt đầu trở đi. Nếu sớm hơn hoặc lịch đã hủy, từ chối và giữ nguyên trạng thái. |
