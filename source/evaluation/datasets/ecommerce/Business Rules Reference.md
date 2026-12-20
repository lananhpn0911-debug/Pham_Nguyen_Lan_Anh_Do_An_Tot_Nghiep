# Quy tắc · Giỏ hàng và đặt hàng

**DỰ THẢO ĐÃ RÀ SOÁT · Chờ người dùng xác nhận.**

| ID | Yêu cầu | Điều kiện và hành vi |
|---|---|---|
| B01 | R01 | Khách thêm một đơn vị sản phẩm còn hàng. Nếu chưa có, tạo dòng số lượng 1. Nếu đã có, tăng một khi tồn kho còn đủ. Nhánh hết hàng và chạm tồn cần xác nhận ở T16–T17. |
| B02 | R02 | Số lượng phải là số nguyên trong [1, tồn kho]. Cả hai biên hợp lệ. Ngoài miền thì từ chối và giữ nguyên giỏ. |
| B03 | R03 | Chỉ hỗ trợ SALE10. Mã khác bị từ chối, tổng không đổi. Khi đủ B04 và B05, giảm 10% tổng tiền hàng trước giảm. |
| B04 | R04 | Tổng trước giảm phải từ 500.000 đồng trở lên. Dưới ngưỡng thì từ chối mã và giữ tổng tiền. Đúng ngưỡng vẫn cần mã hợp lệ, còn hạn. |
| B05 | R05 | SALE10 dùng đến hết ngày hết hạn theo giờ Việt Nam. Sau ngày này, từ chối mã và giữ nguyên tổng tiền. |
| B06 | R06 | Khách xác nhận giỏ có hàng và đủ tồn thì tạo một đơn Chờ xử lý với số tiền sau giảm và làm trống giỏ. Không dùng mã thì số giảm bằng 0. Giỏ trống không tạo đơn. Nhánh thiếu tồn là đề xuất T18, không suy diễn trạng thái giỏ. |
