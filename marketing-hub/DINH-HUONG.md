# Định hướng tương lai

Quy trình gốc 1.14. Trong 1.15 xem thêm [hồ sơ Brain và gửi phiếu cho agent](TUONG-LAI.md).

Mỗi dự án bắt đầu từ một vấn đề mình đã gặp. Bản ghi cuối cùng cần trả lời được vì sao nên thử, phải sửa gì cho phù hợp, khi nào dừng và điều gì đáng giữ lại.

## Đi từ Brain đến thử nghiệm

1. Mở **Giá trị**, chọn đúng Brain và dự án. Ghi mục tiêu cùng tài sản có thật. Trong **Định hướng tương lai**, chọn một ghi chú Markdown hoặc văn bản trên máy mở trình duyệt. Bôi đen phần đã kiểm tra, bỏ tên khách hàng và thông tin riêng. Tệp gốc vẫn ở trình duyệt. Chỉ các trường được lưu đi tới máy chủ Hub. Có thể dùng ghi nhớ, cơ hội phần mềm hoặc bài học đã có của dự án.
2. Chọn **Chuẩn bị yêu cầu cho agent đang có**. Gõ chủ đề công khai đã loại thông tin riêng, chọn thị trường tham khảo có lý do cụ thể và nơi áp dụng. Ví dụ chọn nơi có cách bán hàng mới đã có số liệu. Xem và chuyển yêu cầu cho agent nghiên cứu sẵn có. Hub không tự gọi agent. Yêu cầu thứ hai chỉ nên dùng để tìm phản chứng còn thiếu. Kiểm tra quota nhà cung cấp trước khi chạy.
3. Mở **Đề xuất hướng mới**. Dán danh sách JSON từ agent hoặc thêm từng nguồn bằng biểu mẫu. Hai bộ mẫu có ngày công bố cố định, không tự cập nhật. Kiểm tra từng liên kết, phương pháp, kỳ đo và đơn vị. Nhiều trang dẫn cùng một báo cáo chỉ là một nguồn. Hub chỉ kiểm tra định dạng, đường dẫn, ngày và nhóm tên miền gần đúng. Người duyệt xác minh tính độc lập, chuyển giao và độ đúng. Mã thị trường dùng hai chữ cái, ví dụ GB, KR và VN.
4. Ghi cơ chế, cách áp dụng riêng, lý do có thể sai, cách thử có đối chiếu, mức ban đầu, đích, số mẫu, số ngày và trần chi phí, thời gian. Nếu chưa có mốc ban đầu, đo quy trình hiện tại trước. Các con số trong kế hoạch do người dùng đặt. Chưa có căn cứ thì chưa bắt đầu.
5. Đối chiếu và phản biện. Quy tắc mặc định của bản thử nghiệm cần hai nước tham khảo, hai nhóm tên miền, một thay đổi dương có kỳ so sánh ở nước tham khảo, một nguồn tại nơi áp dụng, nguồn trong 180 ngày tính theo ngày xuất bản, một ghi nhớ được chọn và xác nhận của người duyệt. Số tăng chỉ dùng nhận biết tín hiệu. Tránh suy rộng khi các chỉ số khác nhau. Tín hiệu trái chiều cần lời giải thích. Nếu thiếu thời gian hoặc ngân sách, hãy thu nhỏ phương án. Ngưỡng là lựa chọn thiết kế để sàng lọc, chưa được hiệu chỉnh trên dữ liệu thật.
6. Khi các phương án có cùng thị trường, chỉ tiêu, mức ban đầu, đích, kỳ và cỡ mẫu, Hub ưu tiên phương án dự kiến dùng ít nguồn lực hơn theo cả hai chiều tiền và giờ. Người duyệt kiểm tra xem phương pháp có thật sự tương đương. Mỗi dự án chạy một thử nghiệm cùng lúc. Bắt đầu sẽ khóa tiêu chí. Hạn tính từ ngày máy chủ cộng số ngày đã chọn. Có thể dừng sớm với lý do. Đến hạn, ghi số mẫu, kết quả, công sức, chi phí, bằng chứng và cách làm lần tới. Bài học được lưu thành ghi nhớ cục bộ. Ghi chú đưa vào Brain qua xem trước và xác nhận. Sổ giá trị tài chính được đối soát riêng để tránh cộng hai lần.
7. Chọn **Tạo phương án điều chỉnh**, dùng bài học vừa lưu làm căn cứ, đổi một biến và đặt tên mới. Nếu chỉ đạt một lần, lặp lại với mẫu độc lập trước khi mở rộng.

## Hai hướng đáng thử

**Công cụ giảm công nghiên cứu.** Đo năm ca theo cách hiện tại, rồi năm ca tương đương có dùng lại bằng chứng và câu hỏi chưa được trả lời trong Brain. Cố định yêu cầu về độ đúng, nguồn, thời gian theo dõi và mức độ khó. Đo phút mỗi ca gồm tìm kiếm, kiểm tra và sửa, đồng thời đếm lượt AI và lỗi. Đề xuất thử giảm 20% thời gian. Dừng nếu bỏ sót bằng chứng quan trọng hoặc tốn thêm quota. Chỉ viết phần mềm tự động cho bước lặp đã đo được. Nếu có nhu cầu bán, kiểm chứng riêng với khách bên ngoài.

- [ONS, Anh](https://www.ons.gov.uk/businessindustryandtrade/business/businessservices/articles/artificialintelligenceinukbusinesses/2023to2026) và [Census Bureau, Mỹ](https://www.census.gov/library/stories/2026/08/ai-use-at-work.html) cho thấy cần tách mức sử dụng khỏi thời gian ước tính.
- [Khảo sát tại Việt Nam](https://vnexpress.net/nhieu-doanh-nghiep-viet-than-trong-voi-ai-5151873.html) cho thấy có trở ngại áp dụng. Bằng chứng về thời gian tiết kiệm tại một đơn vị chưa đủ để kết luận thị trường sẵn sàng trả tiền.

**Video giải quyết một quyết định mua.** Lấy một câu hỏi có thật của khách đã ẩn danh, thử hai cách trả lời trên cùng sản phẩm. Một bản theo quy trình hiện tại, một bản có phép thử hoặc so sánh dùng tư liệu hợp lệ của mình. Giữ giá, ưu đãi, đối tượng, thời gian và lời mời hành động tương đương. Đo liên hệ phù hợp hoặc đơn hợp lệ trên cùng mẫu. Nếu dùng tỷ lệ, giữ cùng mẫu số. Kiểm tra chi phí thực hiện. Khi phân phối chênh lệch hoặc không đủ mẫu, chưa quyết định mở rộng.

- [Hàn Quốc](https://blog.youtube/intl/ko-kr/news-and-events/youtube-shopping-gmarket/) báo cáo độ phủ gắn sản phẩm. [Anh](https://newsroom.tiktok.com/tiktokshoplivereport?lang=en-GB) báo cáo doanh số LIVE. [Việt Nam](https://vnexpress.net/tiktok-shop-ap-sat-ngoi-vuong-thi-phan-cua-shopee-5142534.html) có số liệu sàn. Ba chỉ tiêu khác nhau và không cho phép dự báo doanh số của một kênh cụ thể.

## Khả năng chuyển sang hệ thống riêng

Bản hiện tại giữ dữ liệu làm việc trong SQLite của Hub theo từng Brain. Chỉ bản tóm tắt đã xác nhận mới được ghi vào vault. Không tự quét Brain, gọi Cloud Code hay đưa tài liệu riêng vào yêu cầu nghiên cứu. Công cụ đọc rút gọn cho agent là `mkt_value` với `project` và `view=directions`. Nội dung phản hồi có thể vào ngữ cảnh AI. Không đưa bí mật vào các trường văn bản.

Trong **Dùng dữ liệu ngoài Javis**, tải JSON riêng từng dự án. Tệp chứa dữ liệu nhạy cảm gồm căn cứ, URL, kết quả và chi phí. Không đưa lên GitHub. Từ bản mã nguồn chạy `python -X utf8 marketing-hub/direction.py dinh-huong.json` với bản xuất tin cậy. Bộ quy tắc Python chỉ dùng thư viện chuẩn, tính lại thời hạn theo ngày hiện tại. Chưa có ứng dụng độc lập đầy đủ, chức năng nhập lại cả vault, danh sách agent hoặc tự đồng bộ. Đối chiếu trạng thái dự án và nguồn lực hiện tại trong Hub trước khi bắt đầu.
