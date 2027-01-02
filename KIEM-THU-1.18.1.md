# Kiểm thử Marketing Hub 1.18.1

Dữ liệu giả, không dùng tài khoản thật, không gọi AI.

| Trước ở 1.18.0 | Ở 1.18.1 | Bài kiểm |
|---|---|---|
| Đổi cách hỏi, hoặc không gắn câu hỏi: 0 bài học | Giữ bài học, có nhãn, câu đúng đứng đầu | `kiem_thu_strategy.py` |
| Gắn bài cũ vào dự án: lượt mới mất bài học đó | Vẫn còn. Hai dự án khác nhau không đọc của nhau | `kiem_thu_strategy.py` |
| 2 hoặc 4 clip y hệt cùng câu hỏi được xếp ưu tiên | Không. 2 nội dung khác nhau thì vẫn được | `test_reposted_clip_is_one_case` |
| Ba sản phẩm khác nhau ra cùng một đề bài | Mỗi chủ đề có tên và câu hỏi riêng | `test_drafts_are_specific_and_safe` |
| "đánh giá" bị hiểu là hỏi giá | Không chắc ý thì để trống | `test_angle_only_when_sure` |
| Tên gần giống tách rời mà không báo | Nhắc, gộp hoặc tách khi người dùng bấm | `test_similar_names`, `test_merge_and_split` |
| Chat chưa đọc được danh sách | `mkt_value`, `view=video`, chỉ đọc | `test_chat_brief_read_only`, `kiem_thu_quy_trinh.py` |

Sáu chỗ sửa đã được phá ngược có chủ ý. Bài kiểm đều bắt được.

Nâng cấp từ 1.13, 1.14, 1.15, 1.15.1, 1.15.2, 1.16, 1.16.1, 1.17 và 1.18 giữ nguyên dữ liệu.

`kiem_thu_value_ui.py` có lúc báo lỗi khi máy chậm vì mở danh sách trước khi lệnh Duyệt nguồn lưu xong. Lỗi này nằm trong bài kiểm và có từ 1.18.0. Đã sửa để bài kiểm chờ đúng lúc.

## Giới hạn

- Clip đăng lại chỉ nhận ra khi tiêu đề giống nhau và dài từ 5 chữ. Đổi tiêu đề thì không nhận ra.
- Gợi ý cảnh quay nhận theo mẫu câu, có thể bỏ sót. Khi bỏ sót, đề bài để chỗ tự điền.
- Gộp tên chỉ có tác dụng trong Tìm dự án video.
- Chưa thử trên Javis, tài khoản và dữ liệu thật của người dùng.

![Tìm dự án video 1.18.1](docs/video-1.18.1.png)
