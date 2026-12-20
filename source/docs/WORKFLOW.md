# Từ tài liệu đến bộ kiểm thử

1. Trích xuất văn bản từ TXT, Markdown, DOCX hoặc PDF có chữ. Kiểm tra tên và dung lượng trước khi đọc. Xem trước rồi lưu.
2. Chia nội dung theo đoạn. Requirement Analysis dùng cache theo dự án, phiên bản, cấu hình và nguồn. Nếu nhận [] lần đầu, yêu cầu kiểm tra lại một lần. Không có yêu cầu thì dừng thay vì tự tạo.
3. Mỗi dòng rule tạo một ID theo Requirement. Đối chiếu alias ngắn bên trong đúng Requirement. Thiết kế điều kiện, sau đó tạo Scenario bằng Python. Phản hồi sai schema có tối đa ba lần thử ở generate, hai ở request, SDK không tự retry.
4. Sinh Manual theo nhóm Scenario, giữ nguồn theo module. Ngày tham chiếu dùng Asia/Ho_Chi_Minh. REF là mốc tính, Current Date chỉ là metadata. Ngày thao tác mô phỏng cần nêu rõ.
5. Kiểm tra dữ liệu và độ bao phủ, review theo module, chỉ sửa trường có vấn đề chặn và review lại phần thay đổi. Tối đa hai vòng sửa ở luồng compact. Python giải biểu thức ngày sau sửa. Open Point ghi nhận nội dung cần làm rõ, Unsupported Assumption đánh dấu khẳng định thiếu căn cứ.
6. Xuất thiết kế Automation, UAT và dữ liệu tùy chọn. Thiết kế chỉ áp dụng cho ca đủ điều kiện. Nếu lỗi thiết kế phụ, kiểm tra cảnh báo và phần dữ liệu còn thiếu. Bước chính lỗi giữ dữ liệu trước lần chạy.
7. Người dùng tự quyết định duyệt và thực thi. Traceability đo quan hệ nội bộ. Export Center tạo workbook theo lựa chọn, không ghi đè dữ liệu nguồn.
