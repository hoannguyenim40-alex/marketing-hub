# Marketing Hub 1.17.0 · Kiểm tra bản đồ chiến lược

Nền [main 1.16.1](https://github.com/hoannguyenim40-alex/marketing-hub/commit/eb31f2688a9a458eeb868e51e67df546238b9c24). Đọc [sáu phần và các ví dụ](marketing-hub/CHIEN-LUOC.md).

## Kết quả tại máy kiểm thử ngày 02/01/2027

| Hạng mục | Phạm vi | Kết quả |
|---|---|---|
| Python | 11 bộ gồm các luồng hiện có và 19 ca của kiem_thu_strategy.py | Đạt |
| JavaScript | kiem_thu_1161.js kiểm tra ánh xạ số liệu | Đạt |
| Playwright trên Chromium | 3 bộ quy trình, điều hướng và Giá trị. Đã kiểm tra bản đồ ở chiều rộng 390 và 1280 px | Đạt |
| Nâng cấp và quay lui | 1.13.0, 1.14.0, 1.15.0, 1.15.1, 1.15.2, 1.16.0 và 1.16.1 lên 1.17.0. Kiểm tra riêng đường cũ 1.12 → 1.13 | Đạt |
| Đóng gói | CRC, SHA-256, từng tệp so với mã nguồn, extension 1.12.0 | Đạt |

Chromium tại máy kiểm thử gặp lỗi khi dựng trang với phông chữ mặc định. Lần chạy cuối dùng cấu hình phông chữ riêng cho tiến trình kiểm thử. Không sửa phông chữ ứng dụng. Kiểm tra GitHub Actions trên đúng commit để xem kết quả các máy khác.

Giải nén gói cài vào thư mục riêng và chạy lại 31 ca của hai bộ chiến lược và hồi quy 1.16.1. Tất cả đạt với Python 3.12 trên Linux.

## Thử phản chứng

- Đổi trần tiền, giờ hoặc phạm vi được phép trong lúc mở bản đồ. Không lưu được từ thẻ cũ. Tải lại rồi ghi một lần, đổi trần tiếp vẫn thấy quyết định đã lưu.
- Bổ sung kỳ đo có giá trị ròng dương nhờ tránh chi. Thẻ cũ bị từ chối dù kết quả phép thử vẫn đạt. Thẻ mới cảnh báo doanh thu chưa bù chi phí. Không đưa số tiền vào bản tóm tắt cho Javis.

- Đổi căn cứ sau khi duyệt phương án. Máy chủ chặn bắt đầu bằng hồ sơ khác. Khi một thử nghiệm đang chạy, giữ ưu tiên hạn đang có.
- Cùng sản phẩm, khác câu hỏi hoặc gắn dự án khác. Không đưa kết quả cũ vào bài học. Kiểm tra thêm trường hợp có 64 nhận xét mới không liên quan. Khi thiếu chi phí, không tính ròng mỗi giờ.
- Cùng dự án, hai hướng và không có phép thử đang chạy. Yêu cầu chọn hướng. Không gộp số đo giữa các hướng.
- Một cặp có lỗi hoặc năm cặp tốn thêm lượt AI. Máy chủ từ chối quyết định thử lại. Đổi kết quả sau khi mở thẻ hoặc gửi song song nhiều lần chỉ ghi được quyết định hợp lệ duy nhất.
- Tóm tắt Javis chỉ có 5 trường cố định. Đổi Brain không xem được dự án trước. Không tạo việc, ghi tệp Brain, ghi quota hoặc cộng giá trị qua bản đồ.

## Cách chạy lại

Dùng Python 3.12, Starlette, httpx, Node, Playwright và Chromium. Xem [quy trình CI](.github/workflows/kiem-thu.yml) để lấy các mốc nâng cấp. Các lệnh tập trung vào phần vừa đổi gồm

```sh
python build.py
python -X utf8 kiem_thu_strategy.py
python -X utf8 kiem_thu_quy_trinh.py
python -X utf8 kiem_thu_1161.py
node kiem_thu_1161.js
python -X utf8 kiem_thu_value_ui.py
```

Mọi ca dùng dữ liệu tổng hợp và Javis mô phỏng. Chưa gửi việc đến agent thật, chạy trên Brain cá nhân, kiểm chứng hiệu quả kinh doanh hoặc đo token của nhà cung cấp. Sao lưu dữ liệu và Brain trước khi thử. Bản cũ không hiểu liên kết của các quyết định mới và có thể hiện lại gợi ý đã xử lý.
