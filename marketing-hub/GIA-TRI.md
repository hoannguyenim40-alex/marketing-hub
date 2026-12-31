# Marketing Hub 1.14.0 — Giá trị

Mục tiêu là nhận biết vấn đề thật từ những công việc anh đang làm, quyết định thử nghiệm nhỏ, tạo công cụ giải quyết vấn đề và đo lại kết quả. Không phát sinh lượt gọi AI mới từ mục Giá trị.

## Cách dùng
1. Chọn đúng Brain trong Tổng quan. Vào Giá trị, tạo dự án với mục tiêu, loại dự án và tài sản hoặc lợi thế riêng. Gắn nghiên cứu hoặc Hướng nội dung đã có cùng Brain. Liên kết các dự án hỗ trợ nhau.
2. Đánh giá từ dữ liệu đã có. Nghiên cứu dùng lại kết luận thận trọng của Radar 1.13; số mẫu, kênh, cảnh báo và câu hỏi minh chứng được giữ. Chưa có dữ liệu thì chưa kết luận. Lưu cơ hội với giả thuyết và thử nghiệm. Không tự quét hoặc chạy lại AI.
3. Ghi từng lần một tác vụ lặp lại, cùng tên tác vụ, mã lần xảy ra duy nhất, số phút thực tế và bằng chứng. Từ 2 lần có đề xuất khảo sát tự động hóa. Đây là tín hiệu cần thử, chưa phải công cụ chắc chắn sinh lời. Lập đề xuất phần mềm, tiêu chí kiểm tra rồi dùng Codex/Claude Code trên Javis nếu anh chủ động chọn. Chưa có API điều phối Cloud Code được xác minh.
4. Ghi chiến lược, quyết định, bài học và việc tiếp. Xem trước, xác nhận thì ghi mới một tệp Markdown trong `Marketing Hub - Tri thuc` của Brain. Không đọc toàn bộ vault, không tự sửa ghi chú cũ. Ghi chú có thể được đồng bộ theo cấu hình Brain của chủ hệ thống. Tránh nhập bí mật, thông tin khách hàng hoặc token vào nội dung. Mã minh chứng chi tiết và số liệu tiền không được đưa vào ghi chú theo mặc định; người dùng vẫn phải đọc nội dung xem trước.
5. Ghi kỳ đo đã kết thúc, mã công việc nhất quán trên toàn Brain, thu tăng thêm, khoản tiền thực sự tránh chi, chi phí phát sinh và số giờ tiết kiệm ròng (có thể âm). Kỳ tính từ ngày đầu, không gồm ngày cuối. Chỉ bản đã xác nhận góp vào tổng. Không cộng hai lần cùng công việc hoặc cùng khoản tiền thuộc mã khác; phần mềm kiểm tra trùng khoảng ngày cho cùng mã. Khoản tiết kiệm thời gian không tự quy đổi thành tiền. Hủy bản sai có lý do rồi ghi mới.
6. Đặt ngân sách tháng theo từng nhà cung cấp và đơn vị (lượt, token, đồng). Nhập lượng phát sinh đã đối soát từ bảng của nhà cung cấp, không nhập số tổng lũy kế nhiều lần. Mã đối soát phải khác nhau cho mỗi lần; bản hủy vẫn giữ lịch sử, dùng mã chỉnh sửa mới khi nhập lại. Kiểm tra dự kiến trước khi dùng AI. Giá trị này là ngân sách ghi sổ, không phải số dư gói thuê bao và không tự khóa tác vụ cũ. Số bước AI Hướng nội dung do Hub ghi nhận hiển thị riêng, lũy kế theo Brain.

## Tích hợp Javis
- Dùng hợp đồng plugin đã có: `register(ctx)`, `ctx.data_dir`, `ctx.vault_root`, `register_http`, `register_tool`.
- Trang dùng Brain đã chọn qua cài đặt Hub; tool `mkt_value` chỉ đọc Brain đang hoạt động của phiên trò chuyện, không fallback qua Brain gần nhất nếu phiên không có Brain. Truy vấn tool có thể đưa dữ liệu tóm tắt vào ngữ cảnh AI theo cách Javis vận hành, chỉ gọi khi cần.
- Database SQLite hiện tại được bổ sung bảng riêng tiền tố `vh_`; không thay các bảng cũ. Không có dữ liệu cá nhân mẫu trong bản cài. Tệp dữ liệu trong thư mục plugin Javis, không đưa lên GitHub. Phân tách theo đường dẫn Brain chuẩn hóa; giao diện truyền mã scope chống thao tác nhầm khi đổi Brain. Scope không phải cơ chế xác thực; sử dụng quyền Dashboard của Javis.
- Giới hạn hiển thị: tối đa 100 dự án, 10 nguồn/dự án, 100 nguồn mới nhất mỗi loại, 100 bản ghi mới nhất mỗi nhóm; tổng giá trị và quota tính mọi bản hợp lệ. Ghi chú xuất lấy 8 ghi nhớ mới nhất của dự án.
- Không giả định có REST API Second Brain, API quota của các nhà cung cấp hay API giao tác vụ Cloud Code. Không gửi dữ liệu đến các dịch vụ đó. Không tự đồng bộ hoặc đăng bài.

## Cập nhật an toàn
Sao lưu thư mục dữ liệu plugin và Brain trước khi cài. Dùng gói zip ứng viên trong dist để thử trên Brain riêng. Đảm bảo phiên bản hiển thị là 1.14.0, extension vẫn 1.12.0; nếu Javis còn giữ module cũ, khởi động lại Javis. Kiểm tra đọc/ghi Brain đã chọn, không ghi nhầm thư mục, chạy thử workflow cũ. Khi nhánh main đã hợp nhất mới dùng nút cập nhật thông thường. Có thể quay về 1.13; dữ liệu vh_* vẫn trong SQLite nhưng sẽ không hiển thị trên bản cũ. Không xóa bảng vh_* khi rollback.
