# Marketing Hub 1.16.1 · Kiểm tra ba lỗi P0

Ngày 01/01/2027 · Nền [1.16.0](https://github.com/hoannguyenim40-alex/marketing-hub/commit/7901f9a5445c31ef2cec17a62197b9386ebb4843). Chỉ dùng dữ liệu tổng hợp, SQLite tạm và dịch vụ mô phỏng. Không kết nối Javis thật.

## Ba việc nên thử khi duyệt bản sửa

| Thao tác | Kết quả mong đợi |
|---|---|
| Đánh dấu đã xem khi một video VN có câu hỏi. Giữ hai thị trường tham khảo tăng, tỷ lệ VN không đổi. Tăng lên hai video, rồi giảm về một. | Mỗi lần vượt ngưỡng, Radar hiển thị đúng số trước và sau. Thẻ Hôm nay đổi khi không có việc ưu tiên cao hơn. Không nhận mốc cũ. Đánh dấu lại xong không báo lặp. |
| Hồ sơ Brain cho 2 giờ và 10 đơn vị tiền. Phương án cho 4 giờ và 20, dự toán 2 giờ và 10. Bắt đầu rồi tăng trần hồ sơ. Ghi 3 giờ và 11 dù chỉ tiêu đã đạt. | Thẻ ghi trần đã khóa 2 giờ và 10. Kết quả vượt nguồn lực. Ghi nhớ, bản xuất và thẻ Hôm nay không coi lần này là đạt. Bằng đúng hai trần vẫn hợp lệ nếu đủ mẫu và đạt chỉ tiêu. |
| Trong phép thử 7 ngày chọn bài A có 8 đơn rồi chuyển sang B đã đối soát cùng kỳ nhưng thiếu số đơn. Quay về Tự nhập. | Số 8 không sang B. Chặn lưu liên kết thiếu số. Bản nháp thủ công được khôi phục. Số 0 là dữ liệu hợp lệ. Bài chưa đối soát và kỳ 30 ngày không nằm trong lựa chọn 7 ngày. |

## Kết quả cục bộ

Đã tái hiện ba lỗi trên bản gốc. Đã chạy lại các kiểm tra dưới đây trên mã nguồn 1.16.1 và lần nữa trên thư mục giải nén từ ZIP. Tất cả đều đạt trên Linux với Python 3.12 và Node.

- 10 bộ chức năng Python gồm kiem_thu, kho, quy_trinh, rnd, radar, value, direction, foresight, daily và 1161. Bộ [hồi quy mới](kiem_thu_1161.py) có 12 ca, bao gồm từ chối ghi sai nguồn, sai Brain, sai kỳ hoặc số bị sửa, đối soát cũ, trần bằng 0, đổi hồ sơ, gỡ nguồn và đổi đích.
- [Kiểm tra JavaScript](kiem_thu_1161.js) chạy trực tiếp hàm chọn bài và hai hàm ánh xạ trong page.html trên DOM mô phỏng. Thử đơn, lãi, hoa hồng, lượt xem, giá trị thiếu, số 0, hủy đổi bài và trả lại bản nháp.
- 7 lượt nâng cấp có dữ liệu từ 1.12.0, 1.13.0, 1.14.0, 1.15.0, 1.15.1, 1.15.2 và 1.16.0. Đã kiểm tra quay lui và mở lại. Không thay đổi lược đồ SQLite.
- ZIP qua kiểm CRC, mã SHA-256 khớp [version.json](dist/version.json) và cả 30 tệp khớp từng byte với thư mục plugin. Extension giữ nguyên 1.12.0.

Máy cục bộ thiếu Chromium. Xem trạng thái các kiểm tra giao diện tại [GitHub Actions](https://github.com/hoannguyenim40-alex/marketing-hub/actions) của đúng commit. Các bài giao diện dùng trang mô phỏng, không xác nhận hoạt động của máy chủ Javis thực tế.

## Chạy lại

Dùng bản sao kho mã, cài starlette và httpx cho Python 3.12, có Node trên PATH. Bài giao diện cần Playwright và Chromium hoặc Chrome có tên lệnh chromium trên PATH.

```sh
python -X utf8 kiem_thu_1161.py -v
node kiem_thu_1161.js
python -X utf8 kiem_thu_quy_trinh_ui.py
python -X utf8 kiem_thu_daily.py
python -X utf8 kiem_thu_foresight.py
python -X utf8 kiem_thu_direction.py
python -X utf8 kiem_thu_radar.py
git worktree add --detach ../prior-1.16 7901f9a5445c31ef2cec17a62197b9386ebb4843
python -X utf8 kiem_thu_115_upgrade.py ../prior-1.16
```

## Khi cập nhật

Sao lưu kho dữ liệu và Brain trước khi thử trên máy riêng. Tải lại trang để dùng cả biểu mẫu lẫn máy chủ mới. Mốc Radar 1.16.0 chưa lưu số video nên cần xác nhận lại một lần. Phép thử đã bắt đầu trước bản sửa có thể thiếu trần đã khóa. Nếu các chỉ tiêu khác đều đạt, phần đánh giá hiển thị cần đối soát thay vì tự nhận thành công. Không sửa ngược ghi nhớ, tệp Brain hoặc số đã chốt. Kiểm tra thủ công những kết quả từng bị trộn trước khi nâng cấp.
