# Kiểm thử ứng viên 1.14.0
Cơ sở: main 1.13.0, commit 260d27d6cdf1b578a0610e541e61e82d91576e94. Dữ liệu giả lập, thư mục tạm, không dùng tài khoản thật, không gọi mô hình hoặc API nhà cung cấp AI.

| Bộ kiểm tra | Kết quả Linux cục bộ |
|---|---|
| kiem_thu.py | 45 mục đạt |
| kiem_thu_rnd.py | 26 dòng PASS |
| kiem_thu_radar.py | 17 unit test đạt |
| kiem_thu_ui.py | Đạt trên màn hình desktop/mobile |
| kiem_thu_value.py | 5 nhóm đạt (HTTP, tool, Brain, số liệu, quota) |
| kiem_thu_value_ui.py | Đạt dự án, liên kết, ghi chú, giá trị, quota, trích đoạn tệp cục bộ, yêu cầu công khai, đề xuất, đối chiếu, xuất JSON, dừng sớm, desktop/mobile |
| kiem_thu_direction.py | 11 ca đạt, bao gồm tách Brain, số liệu ngược chiều, dữ liệu hết hạn, khóa tiêu chí, so nguồn lực, ghi bài học và chạy Python độc lập |
| kiem_thu_nang_cap.py (1.12) | Đạt đọc/ghi và khôi phục SQLite |
| kiem_thu_value_upgrade.py (1.13) | Đạt giữ nguyên schema và dữ liệu toàn bộ bảng cũ, liên kết nguồn cũ, rollback và backup |
| build.py + unzip -t | Đạt kiểm mã Python, JavaScript, tool và ID UI, tính hash và kiểm tra ZIP |

Kiểm thử riêng: so khớp Brain, không thao tác nhầm scope, không tự tạo job, từ chối nguồn Brain khác, ngăn ghi đè ghi chú và đường dẫn symlink giả lập POSIX, không lưu bằng chứng thô sang ghi chú, từ chối bản xem trước cũ, loại ước lượng khỏi tổng, từ chối kỳ tương lai/trùng kỳ, hoàn tác ghi sổ bằng bản hủy có lý do, không cộng chung các đơn vị quota, chống nhập trùng mã đối soát, không giả định trần quota nếu chưa đặt.

**Giới hạn:** Chưa chạy trên Javis OS thật hoặc Brain thật của chủ hệ thống. Xem kết quả Windows/macOS tại GitHub Actions của đúng commit. Đã sửa lỗi Windows khóa tệp sao lưu trong bộ thử bằng cách đóng kết nối SQLite sau khi đọc. Kiểm thử giao diện chạy cục bộ trên Chromium với bộ xử lý HTTP thật và phiên Javis mô phỏng. Tích hợp dùng giao diện plugin theo tài liệu Javis và hợp đồng 1.13; không xác minh được API trực tiếp cho Cloud Code/Second Brain ngoài giao diện vault cục bộ, cũng không có dữ liệu quota thực của nhà cung cấp. Không tự thực thi cloud task. Không kiểm thử việc đồng bộ ghi chú qua dịch vụ bên ngoài. Back up trước thử nghiệm thật.
