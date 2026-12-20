# Giới hạn V2.0

- Không có lần gọi API thật trong kiểm thử phiên bản này. Hạn mức, khả năng phản hồi của nhà cung cấp và chất lượng model chưa được kiểm chứng lại. Kết quả nghiên cứu V1.3 chỉ áp dụng cho V1.3.
- Lệnh hủy không thu hồi yêu cầu đã gửi. Đợi điểm kiểm tra tiếp theo hoặc hết timeout. Sau khi bắt đầu commit, giao dịch an toàn được hoàn tất.
- Preview văn bản giới hạn 100.000 ký tự. PDF ảnh cần OCR. Chọn file qua hộp thoại Windows. Không triển khai kéo thả.
- Bảng lọc trên bộ nhớ. Dữ liệu lớn có thể cần thời gian khi mở bảng và kiểm tra chất lượng cục bộ.
- DPAPI gắn với người dùng Windows. SQLite, tài liệu nguồn và Excel không được mã hóa toàn bộ. Không chia sẻ thư mục AppData. Chỉ nhập bản sao SQLite tin cậy.
- Automation Design và UAT không phải kết quả thực thi. Phê duyệt và thực thi cần người dùng xác nhận.
- EXE portable chưa ký số. Chưa kiểm tra độc lập trên cả hai phiên bản Windows 10 và 11, các mức DPI thực tế và máy sạch không có Python. Inno Setup chưa có trên máy build.
