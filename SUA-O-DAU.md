# Sửa ở đâu

Dành cho người hoặc AI sửa mã. Người dùng thì xem mục Chỉnh sửa trong `marketing-hub/HUONG-DAN.md`: phần lớn việc sửa làm được ngay trên trang, không cần đụng mã.

| Muốn đổi | Vào đâu |
|---|---|
| Nghiên cứu, nhóm kênh, tốc độ, độ lặp, câu hỏi, dự báo | `marketing-hub/radar.py`, các thao tác `rd_*` trong `plugin.py` và `page.html` |
| Chữ, nút, bố cục, màu của trang | `marketing-hub/page.html`. Mỗi tab là một khối `data-tab="Tên tab"`; màu ở `:root` đầu tệp |
| Thứ tự, tên các mục ở thanh bên | `page.html`, dòng `const MENU` (tên phải khớp `data-tab`) |
| Câu lệnh giao cho AI: trả lời, lọc khách, viết lại, đăng | `plugin.py`, bảng `ASK` |
| Các mục dặn AI ở tab Chỉnh sửa | `plugin.py`, bảng `RULES` |
| Câu lệnh chọn video, rút hướng, viết kịch bản, kiểm | `plugin.py`, hàm `work` |
| Luật chặn kịch bản: chữ cấm, độ dài, bắt có nguồn | `content.py`, các hằng số đầu tệp và hàm `check_script` |
| Một thao tác của nút trên trang | `plugin.py`, hàm `page_action` |
| Công cụ Javis gọi trong chat | `plugin.py`, các hàm `t_...` và chỗ `register_tool` |
| Hạn mức mỗi ngày, mức tăng dần của nick mới | `store.py`, `DEFAULTS` và `RAMP` |
| Bài học AI đọc lại, nhắc bài tới kỳ đo, số lấy lại từ bài đã đăng | `content.py`, các hàm `lessons`, `due`, `posts`; mục Đang chờ bạn ở `page.html`, chỗ `fill("todo"` |
| Cách tính điểm | `store.py`, hàm `score_of` |
| Nền tảng đổi giao diện, đọc bài bị hỏng | `extension/collector.js`, phần `READERS` |
| Điền sẵn bài, khoanh nút khi làm lần lượt | `extension/assist.js` |
| Messenger đổi giao diện, đọc tin nhắn bị hỏng | `extension/messages.js` |
| Che số điện thoại, mã xác thực trong tin nhắn | `plugin.py`, `_CHAT_HIDE` |

## Đóng gói

```
python build.py 1.10.5 "Sửa: câu nói rõ đã đổi gì"
```

Lệnh này kiểm cú pháp, kiểm trang không gọi tới ô đã xoá, tăng phiên bản, ghi `CHANGELOG.md` và tạo `dist/marketing-hub.zip`. Có lỗi thì dừng, không tạo gói. Extension chỉ tăng số khi thư mục `extension` thật sự đổi, để lần sửa trang khỏi bắt cập nhật Chrome.

## Phải chạy được trên cả macOS và Windows

Yêu cầu của chủ, áp dụng cho mọi phần. Máy chạy Javis và máy đang mở trang có thể khác hệ điều hành.

- Python: mở tệp chữ luôn ghi `encoding="utf-8"`; ghép đường dẫn bằng `Path`; tên tệp đi qua `_slug` (Windows cấm `\ / : * ? " < > |` và dấu chấm hay khoảng trắng ở cuối); đường dẫn dưới 260 ký tự.
- Đường dẫn lưu trong kho dùng `/`. Hỏi máy chạy Javis bằng `OS` trong `plugin.py`, hỏi máy đang ngồi bằng `WIN` trong `page.html`.
- Lời hướng dẫn nói cả hai cách khi hai hệ khác nhau. Thanh cuộn trên Windows luôn chiếm chỗ: xem thử với thanh cuộn thật.
- Trước khi phát hành chạy `python kiem_thu.py`. GitHub tự chạy lại nó trên máy Windows và máy Mac mỗi lần đẩy mã.

## Giữ nguyên khi sửa

- Extension không bao giờ tự bấm nút cuối: Đăng, gửi, Thích, Thêm bạn bè.
- Việc AI đọc chữ của người lạ chạy ở mức `auto`. Mức `full` chỉ dùng cho câu lệnh cố định, không nối thêm chữ nào.
- Thêm cột dữ liệu thì thêm vào danh sách cột trong `store.py`, không sửa bảng cũ: máy đang dùng tự nâng lên.
