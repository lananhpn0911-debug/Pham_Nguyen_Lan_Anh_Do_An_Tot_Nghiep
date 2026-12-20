# TestGen AI V2.0 – Windows Desktop Edition

## Mở ứng dụng

1. Giải nén toàn bộ gói vào một thư mục có quyền đọc, ví dụ D:\Apps\TestGenAI.
2. Mở dist\TestGenAI rồi nhấp đúp **TestGenAI.exe**. Giữ nguyên thư mục _internal cạnh EXE. Có thể tạo shortcut Windows tới file EXE.
3. Đăng ký nếu dùng lần đầu. Nếu đã có dữ liệu, xem phần chuyển đổi bên dưới trước khi đăng ký.
4. Dữ liệu nằm ở %LOCALAPPDATA%\TestGenAI. Không cần cài Python, pip, khởi động server hoặc mở trình duyệt. Bản portable dành cho Windows x64.

## Chuyển từ V1.4

Đóng ứng dụng cũ. Sao lưu storage\database\testgen.sqlite. Nếu chạy từ dist trong dự án cũ và AppData chưa có DB, phần mềm tự sao chép SQLite bằng backup API và kiểm tra toàn vẹn. Nếu giải nén ở nơi khác, chọn **Nhập SQLite từ bản cũ** tại cửa sổ đăng nhập trước khi tạo tài khoản. Chọn tệp testgen.sqlite. Chức năng nhập từ giao diện chỉ dành cho DB đích chưa có tài khoản. Không đồng bộ hai bản DB sau nhập. Giữ nguyên bản gốc để khôi phục.

Thông tin provider trong DB được giữ lại. Nhập khóa tại Cài đặt trên máy mới. Khóa của phiên giao diện cũ không tự chuyển. Không gửi khóa qua chat.

## Phát triển

Trong thư mục source của gói, dùng Python 3.13 x64 và môi trường riêng.

```bat
py -3.13 -m venv .desktop
.desktop\Scripts\python -m pip install -r requirements-dev.txt
.desktop\Scripts\python main.py
.desktop\Scripts\python -m pytest tests -p no:cacheprovider --basetemp=.qa-desktop
.desktop\Scripts\ruff check main.py ui core models services database utils config tests evaluation
.desktop\Scripts\python -m PyInstaller TestGenAI.spec
```

Chỉ dùng .qa-desktop cho dữ liệu thử vì pytest sẽ làm trống thư mục này. Để tạo bộ cài sau khi build, mở TestGenAI.iss bằng Inno Setup 6 và chọn Compile. Xem docs/USER_GUIDE.md và FINAL_CODE_REVIEW.md.
