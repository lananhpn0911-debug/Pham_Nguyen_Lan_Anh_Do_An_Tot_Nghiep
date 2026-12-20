# Trình diễn TestGen AI Desktop

- Nhấp đúp TestGenAI.exe trong dist/TestGenAI. Giữ toàn bộ thư mục. Nếu lần đầu có dữ liệu cũ, nhập SQLite trước khi tạo tài khoản.
- Đăng ký bằng email và mật khẩu từ 8 đến 256 ký tự. Đăng xuất ở cuối sidebar.
- Tạo dự án ở Tổng quan hoặc Dự án. Nhấp đúp một hàng để mở, chọn nhanh trên thanh trên cùng. Kiểm tra dự án đang chọn trước mỗi lần sinh.
- Mở Cài đặt, đặt tên cấu hình, kiểm tra Base URL, model, khóa, timeout, nhiệt độ và token. Test Connection gửi một lời chào thật. Việc lấy danh sách model cũng dùng mạng. Nhà cung cấp có thể tính phí. Chọn Lưu và kích hoạt.
- Sinh Test Case → Chọn tài liệu → đọc bản xem trước → Lưu tài liệu. Hỗ trợ TXT, Markdown, PDF có chữ và DOCX tối đa 10 MB mỗi tệp. Bản xem trước giới hạn 100.000 ký tự. Toàn bộ nội dung đã lưu sẽ được dùng để sinh. Chỉ tải tài liệu được phép gửi cho nhà cung cấp.
- Chọn chế độ, ngày, ngôn ngữ và đầu ra. Nhấn Chạy AI Agent. Khi đã có dữ liệu, đọc xác nhận thay thế. Thanh chuyển động biểu thị đang xử lý. Tên giai đoạn đến từ callback thực. Hủy tác vụ có hiệu lực ở điểm kiểm tra tiếp theo. Nếu có yêu cầu đang gửi, chờ phản hồi hoặc timeout.
- Kiểm tra Requirements, Business Rules và Test Scenarios. Trong Manual Test, tìm theo nội dung, lọc hoặc nhấn tiêu đề cột để sắp xếp. Chọn một dòng để đọc chi tiết. Nhấp đúp để chỉnh sửa. Chỉ duyệt sau khi kiểm tra. Trạng thái thực thi do người dùng ghi nhận.
- Traceability Matrix → Mở Manual Test. Review Center → AI Review → chọn khoảng trống và sinh bổ sung nếu có. Automation và UAT là tài liệu thiết kế.
- Export Center → chọn định dạng → Xuất Excel → chọn tệp .xlsx. Sau khi lưu, mở tệp hoặc thư mục. Nếu Excel đang khóa tệp, đóng tệp và thử lại.
- Không có mạng vẫn có thể quản lý dự án, nhập thủ công Requirement, Scenario, Manual Test theo thứ tự và xuất Excel. SRS mẫu ở source/samples/sample_srs.md trong ZIP.

## Ghi nhớ cấu hình

Chỉ cần lưu và kích hoạt một lần cho tài khoản trên máy này. Sau khi khởi động lại, trạng thái Đã lưu trên máy cho biết khóa đã được đọc thành công. Để trống ô khóa nếu chỉ chỉnh model hoặc timeout. Khi đổi địa chỉ, hãy kiểm tra lại khóa cho địa chỉ mới.
