# TestGen AI V2.0 – Windows Desktop

Ứng dụng tạo ca kiểm thử trên Windows. Xem [hướng dẫn sử dụng, chuyển dữ liệu và phát triển](source/README.md).

## Chạy bản Windows x64

Tải toàn bộ dự án bằng **Code → Download ZIP** và giải nén. Mở [dist-rebuilt/TestGenAI](dist-rebuilt/TestGenAI) rồi chạy **TestGenAI.exe**. Giữ nguyên thư mục **_internal** bên cạnh tệp EXE.

Bản này được đóng gói bằng Python 3.14.7 và PyInstaller 6.22.3, chưa có chữ ký số. Nếu Windows chặn EXE, có thể chạy mã nguồn theo hướng dẫn dưới đây.

## Chạy từ mã nguồn

Trong PowerShell tại thư mục gốc của dự án, với Python 3.14 x64 đã cài đặt:

~~~powershell
cd source
python -m venv .desktop
.\.desktop\Scripts\python.exe -m pip install -r requirements.txt
.\.desktop\Scripts\python.exe main.py
~~~

Dữ liệu người dùng được lưu tại %LOCALAPPDATA%\TestGenAI. Không đưa khóa API hoặc dữ liệu đăng nhập lên GitHub.
