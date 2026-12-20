# Yêu cầu · Giỏ hàng và đặt hàng

**DỰ THẢO · Chờ người dùng xác nhận.**

| ID | Mục tiêu | Trích nguyên văn |
|---|---|---|
| R01 | Thêm sản phẩm | Khách thêm một sản phẩm còn hàng vào giỏ. Nếu đã có sản phẩm này, số lượng tăng một khi vẫn đủ tồn kho. |
| R02 | Điều chỉnh số lượng | Khách đặt số lượng bằng số nguyên từ 1 đến số lượng tồn kho, kể cả hai đầu. Giá trị ngoài khoảng này bị từ chối và giỏ giữ nguyên. |
| R03 | Mã giảm giá | Giỏ chỉ hỗ trợ mã SALE10. Mã khác bị từ chối và không làm thay đổi tổng tiền. Khi áp dụng thành công, giảm 10% tổng tiền hàng trước giảm. |
| R04 | Ngưỡng tối thiểu | Để dùng mã, tổng tiền hàng trước giảm phải từ 500000 đồng trở lên. Nếu thấp hơn, từ chối mã và giữ nguyên tổng tiền. |
| R05 | Ngày hết hiệu lực | Mã SALE10 dùng được đến hết ngày hết hạn ghi trên mã theo giờ Việt Nam. Sau ngày đó, từ chối mã và giữ nguyên tổng tiền. |
| R06 | Đặt hàng | Khi khách xác nhận giỏ có hàng và đủ tồn kho, tạo một đơn ở trạng thái Chờ xử lý với số tiền sau giảm và làm trống giỏ. Không tạo đơn từ giỏ trống. |
