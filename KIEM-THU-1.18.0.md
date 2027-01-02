# Kiểm thử Marketing Hub 1.18.0

Bản thử cho #5. Nền 1.17.0 tại `92ae6b3576dded8d677f60e075efa423807fc8a4`. [Hướng dẫn sử dụng và quay lui](marketing-hub/TIM-DU-AN-VIDEO.md).

## Đã chạy trên Linux với Python 3.12 và dữ liệu tổng hợp

| Phạm vi | Kết quả |
| --- | --- |
| 11 bộ Python hiện có | Đạt, gồm 19 ca chiến lược và 16 ca video trong cùng lệnh kiểm tra chiến lược |
| Kiểm tra JavaScript và ba bộ giao diện Chromium | Đạt, gồm mở từ dự án trống, điền phiếu chưa gửi, xem trước, tra theo tên, theo dõi, ẩn và khôi phục ở màn hình thử |
| Nâng cấp và quay lại | Đạt từ 1.13.0, 1.14.0, 1.15.0, 1.15.1, 1.15.2, 1.16.0, 1.16.1, 1.17.0. Đường cũ 1.12 → 1.13 cũng đạt |
| Gói ZIP | Đã kiểm CRC, SHA-256 và so từng tệp với mã nguồn. Extension giữ 1.12.0 |
| Giải nén độc lập | Đạt 47 ca của ba bộ video, chiến lược, hồi quy 1.16.1 và thử riêng 1.17.0 → 1.18.0 → 1.17.0 → 1.18.0 |

## Điểm cần phản biện

- Cùng một câu hỏi được dẫn lại sáu lần cho ra một câu hỏi. Khác biệt diễn đạt hoặc hai bài cùng dẫn một nghiên cứu với nội dung khác nhau vẫn cần người duyệt truy nguồn. Không suy ra số người mua từ số video.
- Thử nguồn quá hạn, thông tin ra mắt mâu thuẫn, thiếu mẫu tại nơi áp dụng, bài cũ, đơn chưa xác nhận hoặc đổi phiên bản, dự án tạm dừng và giá trị ròng âm. Không tự gán doanh thu hay đề xuất sản xuất.
- Kiểm tra đổi Brain, đổi dự án, rút phiếu đã duyệt, đổi trần, sửa quan sát giữa lúc đọc và lưu, hai người chọn đồng thời. Máy chủ đối chiếu lại dữ liệu trước khi lưu, chỉ ghi lựa chọn theo dự án.
- Địa chỉ nhập không được truy cập. Thử dữ liệu có HTML và chỉ dẫn cài cắm. Bản chép chỉ lấy mẫu cố định và chỉ tiêu đã kiểm tra.
- Giao diện dùng Javis mô phỏng. Không mở tài khoản thật, gửi agent thật, đo chi phí nhà cung cấp hay cài lên Javis đang vận hành. Chưa có dữ liệu về hiệu quả thương mại.

## Chạy lại

Dùng Python 3.12, Starlette, httpx, Node và Chromium có Playwright. Đặt bản 1.17.0 cạnh thư mục kiểm thử.

```sh
python build.py
python -X utf8 kiem_thu_strategy.py
python -X utf8 kiem_thu_value_ui.py
python -X utf8 kiem_thu_115_upgrade.py ../prior-1.17
node kiem_thu_1161.js
```

Trong lần chạy cục bộ, trình duyệt dùng cấu hình phông chữ riêng cho tiến trình thử. Đặt biến môi trường VIDEO_SCREENSHOTS=1 nếu cần tạo lại ảnh minh họa.

## Ảnh với dữ liệu giả

[Máy tính 1280 px](docs/video-1280.png) · [Điện thoại 390 px](docs/video-390.png)
