# Ứng viên 1.15.0

Phát triển trên release/1.14.0 tại 04b45e07259d9d480ac9b730e24c7190528c5150. Dùng thư mục tạm, dữ liệu mô phỏng và bản mẫu nguồn công khai. Không dùng tài khoản thật. Không gộp vào main.

| Bộ kiểm tra | Kết quả cục bộ |
|---|---|
| kiem_thu.py | Đạt luồng cũ |
| kiem_thu_rnd.py | Đạt thu thập và đo kết quả |
| kiem_thu_radar.py | 17 ca đạt |
| kiem_thu_ui.py | Đạt giao diện cũ trên Chromium |
| kiem_thu_value.py | Đạt tách dữ liệu Brain, ghi sổ, ghi chú và quota |
| kiem_thu_value_ui.py | Đạt trích chọn, hủy trước khi gửi, gửi đúng một lần, nộp qua tool, duyệt và dùng lại, xuất JSON, kiểm tra chiều rộng màn hình |
| kiem_thu_direction.py | 11 ca đạt |
| kiem_thu_foresight.py | 10 ca đạt, bao gồm hai kỳ, thị trường trùng hoặc trái chiều, nguồn lỗi, hồ sơ, thời hạn, quota, nộp đồng thời và mã chỉ dùng một lần |
| kiem_thu_nang_cap.py | Đạt kiểm tra cơ sở dữ liệu cũ 1.12 |
| kiem_thu_value_upgrade.py | Đạt nâng cấp từ 1.13 và quay lại |
| kiem_thu_115_upgrade.py | Đạt 1.14 → 1.15 → 1.14 → 1.15 với thử nghiệm đang chạy, ngân sách, ghi nhớ, hồ sơ |

Bốn bộ direction, foresight, value và value_ui đã chạy đạt trên mã giải nén từ ZIP. Đã kiểm CRC, đối chiếu SHA-256 với dist/version.json và đối chiếu từng tệp với mã nguồn. Extension giữ phiên bản 1.12.0.

Xem kết quả Windows và macOS trong GitHub Actions của đúng commit. Máy chủ Javis và dịch vụ agent thật chưa được thử. Bài kiểm tra giao diện mô phỏng /agents và /reminders, dùng handler và cơ sở dữ liệu thật của plugin. Chưa có số đo trên công việc của chủ Brain. Ví dụ thị trường chỉ giúp thiết kế phép thử.

Khi thử thực tế, sao lưu dữ liệu rồi dùng một Brain thử. Chọn agent được phép tra cứu nguồn công khai và dùng công cụ của plugin. Kiểm tra đúng Brain, đúng agent, không có mã phiếu ở ngoài nhiệm vụ được chọn, có phản hồi chờ duyệt và chỉ có một tác vụ được tạo. Nếu bất kỳ bước nào sai, ngừng gửi, kiểm tra lịch của Javis và quay về bản trước bằng bản sao lưu.
