# Marketing Hub 1.13.0 · Kết quả kiểm thử

Ngày 31/12/2026 · Nền [1.12.0, commit 8373d2d](https://github.com/hoannguyenim40-alex/marketing-hub/commit/8373d2dfa370f11a1f4a069f2a8e7f67a7bea0dc). Bản này được xây dựng và kiểm thử trong môi trường riêng. Extension giữ nguyên bản 1.12.0.

## Cài thử và quay lại

1. Đợi các việc đang chạy hoàn tất. Lưu bản cài 1.12.0 đang dùng. Dừng Javis trước khi sao lưu cả thư mục dữ liệu Marketing Hub, gồm marketing-hub.sqlite3 và các tệp đi kèm. Ưu tiên thử trên bản sao.
2. Trong Marketing Hub, mở **Cài đặt**, điền tên kho `hoannguyenim40-alex/marketing-hub` rồi chọn **Cập nhật tất cả** khi thấy phiên bản 1.13.0. Nếu cần cài từ tệp, dùng `dist/marketing-hub.zip` trong **Năng lực → Công cụ**, bật plugin và tải lại trang.
3. Kiểm tra Brain, kho bài, kịch bản cũ và Chrome đã ghép. Mở **Nghiên cứu → Xem mẫu minh họa** trước khi dùng nguồn thật. Đây là mẫu giả về nghề gốm, không lưu vào kho. Nếu chỉ cần đọc báo cáo, bấm **Đọc lại kho**.
4. Muốn quay lại, dừng các lịch nghiên cứu ở từng chủ đề, đợi lượt đang chạy xong rồi sao lưu trạng thái mới. Dùng lại bản 1.12.0 và bản sao dữ liệu tương ứng khi Javis đã dừng ghi. Khôi phục bản sao cũ sẽ thiếu những gì phát sinh sau thời điểm sao lưu. Giữ cả hai bản để đối chiếu.

## Sáu chức năng có thể thử

| Câu hỏi | Hub xử lý thế nào |
|---|---|
| Tín hiệu tăng ở nhiều kênh hay chỉ một video? | Hai mốc cho vận tốc. Ba mốc cho tỷ số tốc độ. So kênh hiện diện trong hai kỳ 7 ngày, mỗi kênh một phiếu. |
| Khi nào cần đổi góc? | So hiệu suất bài cùng kênh, định dạng, loại trang và nhóm tuổi. Cảnh báo cần cả mức lặp đã xác minh và hiệu suất giảm trong mẫu so được. |
| Cách kể nào đã bị lặp? | Tách trùng tiêu đề, nhãn tình tiết và kết thúc, bản đăng lại. Có thể bổ sung URL kênh khi Chrome thiếu định danh. |
| Còn câu hỏi nào đáng làm? | Gom câu hỏi từ phần bình luận đọc được, kèm nguồn và số video. Loại câu đã được đánh dấu giải đáp khỏi danh sách gợi ý. |
| Điều gì có thể khiến nhận định sai? | Hiện tín hiệu trái chiều nếu có. Yêu cầu ghi lý do phản bác trước khi chốt, cho phép ghi bằng chứng riêng, ngân sách và điều kiện dừng. |
| Phép thử có đáng tiền và thời gian? | Đóng băng dự báo và hai bảng xếp hạng, đối chiếu theo kỳ 1, 7, 14 hoặc 30 ngày. Theo dõi xem hết, chia sẻ hoặc theo dõi mới trên 1.000 lượt xem, hoặc thu nhập ròng mỗi giờ. Phép thử vượt ngân sách tính là chưa đạt. |

**Cách đọc gợi ý.** Ngưỡng ban đầu được đặt để thử nghiệm. “Thử nhỏ” cần ít nhất ba kênh tăng tốc từ 25%, chiếm ít nhất một nửa số kênh đo được và mẫu đủ ổn định. “Đổi góc” cần tối thiểu sáu video có nhãn thủ công, đủ độ bao phủ, từ một nửa số có nhãn lặp tình tiết giữa các kênh, hiệu suất còn tối đa 80% kỳ trước và số kênh khớp không giảm. Một tiêu đề giống nhau không đủ để kết luận. Hệ thống chưa thể tự nhận ra nhiều kênh cùng chủ. Cần mở nguồn để kiểm tra hình, lời thoại và quan hệ đăng lại.

**Chi phí.** Phân tích mới chạy cục bộ, không gọi mô hình AI. Chat, viết và kiểm tra kịch bản vẫn có thể dùng quota. Mỗi chủ đề chọn 1–10 nguồn công khai trên một nền tảng, mỗi nguồn tối đa 20 bài mỗi lượt. Quét dùng hạn mức Chrome chung. Nút đặt lịch lặp mỗi 24 giờ trong tối đa 14 ngày. Báo cáo dùng tối đa 6.000 quan sát của dự án trong 14 ngày, có cảnh báo nếu chạm trần. Không tự đưa việc nghiên cứu sang đăng bài, tin nhắn, Drive hay AVI.

## Kiểm tra trên gói cài đã giải nén

| Phạm vi | Kết quả |
|---|---|
| Bộ gốc | 45/45 đạt trên Linux, gồm ghép Chrome giả lập, Brain, dữ liệu, nhắn tin và hẹn đăng với dịch vụ giả lập |
| Hồi quy A–X | 24/24 đạt. Có thêm kiểm tra HTTP nhận bài, giới hạn, cách ly dự án, đối soát và từ chối liên kết sai |
| Nghiên cứu | 17/17 đạt. Có kiểm tra ranh giới tuần, số đếm làm tròn, nguồn lỗi, lịch hết hạn, 8 yêu cầu xếp lịch đồng thời, ngân sách, hai bảng xếp hạng và 6.001 quan sát |
| Giao diện | Chromium 133 với dịch vụ giả lập. Tạo chủ đề, mở mẫu, lập và dừng lịch, gắn nhãn, chốt dự báo, chuyển tab, gắn bài với bản 1 khi đã có bản 2. Kiểm tra độ rộng 1.280 và 390 px |
| Dữ liệu | Kho SQLite mẫu do mã 1.12.0 tạo. Đọc ghi ở 1.13.0, mở lại bằng 1.12.0, thử bản sao lưu và kiểm tra toàn vẹn đạt |
| Đóng gói | Kiểm tra cú pháp Python và JavaScript, danh sách công cụ, tệp nén, 22 tệp khớp mã đã kiểm tra. Extension không đổi |

**Các lỗi đã sửa.** Khôi phục số đo và ngày của từng lượt trước khi lọc, xếp và cắt danh sách. Loại bài ở lượt A vẫn giữ bài ở lượt B. Chuẩn hóa các liên kết video nhận diện được và đếm trùng trong một lượt một lần. Tách ngày đăng chưa rõ. Chặn các hướng trùng góc, hạ mức căn cứ khi thiếu kênh, tuổi bài hoặc trích dẫn. Tách dùng lại theo Brain, sản phẩm, mã, biến thể, thông số và tùy chọn tham khảo Nhật. Ghi liên kết, giờ đăng, phiên bản, câu mở và kỳ đối soát. Một bài có thể có nhiều mốc, mỗi kỳ chỉ ghi một kết quả và được xác nhận từ số tạm tính một lần. Dữ liệu cũ không tự suy đoán kỳ.

**Giới hạn.** Chưa chạy trên Javis thật, Windows hoặc macOS, chưa kết nối tài khoản mạng xã hội, Drive hay AVI thật. Chưa có thử nghiệm dài ngày để xác nhận độ chính xác dự báo hay tỷ lệ tiết kiệm quota. Các bài kiểm tra không chứng minh sẽ không có xung đột ngoài thực tế.

## Thử nghiệm đầu tiên

Chọn một câu hỏi cụ thể, một nền tảng và 3–5 kênh công khai. Quét một lượt, xem Chrome có đọc đủ kênh, ngày, loại video và lượt xem hay không. Chỉ bật lịch khi các nguồn hữu ích. Trong 14 ngày, kiểm tra một số video trong và ngoài nhóm đầu. Khi chốt một phép thử, so tối đa ba lựa chọn theo điểm tương tác với ba lựa chọn theo tốc độ trên cùng mẫu. Đặt trước một chỉ tiêu và giới hạn chi phí. Nếu hướng mới không giúp phát hiện sớm hơn hoặc giảm chi phí cho mỗi lần thử đạt mục tiêu, giữ quy mô hiện tại.

## Dành cho người kiểm tra mã

Mã nguồn ở thư mục marketing-hub, gói cài ở dist. Từ thư mục gốc, dùng Python 3.12 có starlette, httpx và Node.js. Bài giao diện cần Playwright và Chromium. Bài nâng cấp cần thư mục mã gốc 1.12.0 đáng tin cậy.

```sh
python build.py
python kiem_thu.py
python kiem_thu_rnd.py
python kiem_thu_radar.py
python kiem_thu_ui.py
python kiem_thu_nang_cap.py /path/to/original-1.12.0
```

SHA-256 gói cài

```
71c86489c4402c72f9b791c95e491c920c3c3ee9004bc6b5d6aa393582185ed2
```
