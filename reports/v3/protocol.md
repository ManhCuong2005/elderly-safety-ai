# Quy ước thí nghiệm CameraAI v3

Quy ước này áp dụng trước khi tính dự đoán trên tập kiểm thử mới. Mục tiêu là đo khả năng nhận diện một lần ngã mô phỏng trên người chưa dùng trong hai lần thử trước. Không dùng kết quả để kết luận về độ an toàn khi giám sát ngoài thực tế.

## Rà dữ liệu

- Đối chiếu SHA-256, giải mã video, trích MoveNet ở 10 Hz với cùng tiền xử lý như ứng dụng. Mỗi nội dung tệp chỉ có một đại diện. Giữ bản gốc.
- Duyệt bằng các khung lấy mẫu. Ảnh xem nhanh được lưu ở 5 Hz cho nhóm có nhãn gốc Fall và 1 Hz cho nhóm còn lại. Xem các mốc dày hơn quanh chuyển động nghi ngờ. Mốc ngã là ước lượng bằng hình ảnh, không do bộ phân loại quyết định.
- Chỉ lấy ca mới khi thấy quá trình mất thăng bằng và tiếp xúc sàn. Không tự xem hành động ngồi xuống ghế, cúi người hoặc bước hụt là ngã. Giữ riêng trường hợp che khuất, sai hướng, lặp sự kiện hoặc chưa phân biệt được. Giữ nguồn gốc nhãn cũ.
- Dùng các clip sinh hoạt qua rà ảnh mẫu với nhãn hoạt động từ dữ liệu gốc, bỏ phần biên. Đây là nhãn sơ bộ, chưa được chuyên gia xác nhận. Không suy rộng đoạn bình thường từ clip Fall không rõ mốc.
- Không bỏ ca ngã trong validation hoặc test vì không tìm được vai, hông hoặc không sinh được đặc trưng. Nếu không phát cảnh báo đúng hạn thì tính là bỏ sót.

## Chia tập

- Gom người, mã lượt quay và bản sao liên quan trước khi chia. Cách ly các nhóm từng tham gia test của hai phiên bản trước. Tập test v3 chỉ lấy nhóm chưa từng tham gia bất kỳ tập nào ở hai phiên bản đó. Chia một lần theo seed 37, ưu tiên có ít nhất hai người với ca ngã ở mỗi tập. Không chọn tập dựa trên đầu ra model.
- Chọn model và ngưỡng trên validation. So sánh Logistic Regression, Random Forest và HistGradientBoosting của scikit-learn. Giữ đặc trưng nhân quả. So sánh cấu hình gốc với lấy mẫu đặc trưng dày hơn và cửa sổ ngắn hơn. Giữ điều kiện xóa lịch sử khi mất dấu dài hoặc vị trí nhảy xa.
- Ưu tiên số ca bắt được trong giới hạn tối đa 1 báo giả mỗi giờ sinh hoạt đã gán nhãn, rồi ít báo giả, ít cảnh báo ngoài khoảng chấm và trễ thấp. Nếu không có phương án đạt giới hạn, báo rõ. Không hạ giới hạn sau khi xem test. Không tự thay model mặc định.
- So sánh model đã chốt với pilot trên cùng tập test mới. Giữ cấu hình, danh sách tệp, phiên bản thư viện, phân bố mẫu và kết quả theo clip để có thể kiểm tra lại.

## Cách tính

Mỗi ca được ghép tối đa một cảnh báo trong khoảng từ 0,25 giây trước lúc bắt đầu mất thăng bằng đến 1,5 giây sau mốc chạm. Báo giả được tính trong các khoảng sinh hoạt có nhãn trên clip No_Fall. Báo ngoài vùng chấm được liệt kê riêng. Precision và F1 chỉ tính trong phạm vi này. Không coi các cửa sổ chồng nhau là ca độc lập. Ghi thời lượng sinh hoạt thực và khoảng tin cậy Wilson cho tỷ lệ phát hiện để thấy giới hạn cỡ mẫu.
