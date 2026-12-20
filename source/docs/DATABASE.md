# SQLite

Đường dẫn mặc định là %LOCALAPPDATA%/TestGenAI/testgen.sqlite. TESTGEN_DB cho phép đặt DB tách biệt khi kiểm thử. Dừng ứng dụng trước khi sao lưu hoặc phục hồi. Không ghi đè file đang mở.

users lưu email chuẩn hóa và salt kèm PBKDF2-HMAC-SHA256 với 600.000 vòng. projects thuộc một owner. ai_configurations lưu cấu hình theo owner, chỉ một cấu hình active và không có trường khóa bí mật. project_options giữ ngày, ngôn ngữ, chế độ và các loại đầu ra.

documents lưu văn bản, tên và digest theo dự án. requirements → test_scenarios → test_cases → test_data có khóa liên kết theo cặp project và code. test_plans độc lập. generation_runs giữ metadata, snapshot và quality. generation_history ghi hoạt động. analysis_cache lưu phân tích theo project và digest.

V2.0 giữ schema cũ. initialize chạy DDL idempotent. Lưu kết quả kiểm tra snapshot cũ để ngăn ghi đè thay đổi đồng thời. Xóa dự án có cascade. SQLite và bản lưu chứa văn bản chưa mã hóa, cần giới hạn quyền truy cập máy.

Khóa API được mã hóa bằng Windows DPAPI dưới thư mục credentials của DB. Sao chép SQLite từ V1.4 không chuyển khóa cũ. Đăng nhập lại và cấu hình khóa trên hồ sơ Windows mới.
