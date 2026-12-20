# Quy tắc · Đặt lịch khám

**DỰ THẢO ĐÃ RÀ SOÁT · Chờ người dùng xác nhận.**

| ID | Yêu cầu | Điều kiện và hành vi |
|---|---|---|
| B01 | R01 | Người đặt chọn khung giờ của một bác sĩ. Mỗi khung có sức chứa một lịch. Chỉ cho chọn khung còn trống có giờ bắt đầu sau thời điểm hiện tại theo giờ Việt Nam. Chọn chưa giữ chỗ. |
| B02 | R02 | Khi xác nhận, hệ thống kiểm tra lại khung. Nếu khung vẫn trống và chưa bắt đầu, tạo một lịch Đã đặt và đánh dấu khung Bận. Nếu không, từ chối và không tạo lịch. |
| B03 | R03 | Chỉ đổi lịch Đã đặt chưa bắt đầu sang khung khác còn trống trong tương lai của cùng bác sĩ. Đổi thành công thì giữ trạng thái Đã đặt, giải phóng khung cũ và đánh dấu khung mới Bận. Nếu không đạt điều kiện, giữ nguyên lịch và cả hai khung. |
| B04 | R04 | Người đặt chỉ được hủy lịch Đã đặt trước giờ bắt đầu. Khi hủy, chuyển lịch thành Đã hủy và giải phóng khung. Các yêu cầu hủy khác bị từ chối và không thay đổi dữ liệu. |
| B05 | R05 | Nhân viên chuyển lịch Đã đặt sang Hoàn tất từ giờ bắt đầu trở đi. Nếu sớm hơn hoặc lịch đã hủy, từ chối và giữ nguyên trạng thái. |
