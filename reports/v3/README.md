# CameraAI v3 · Kết quả thực nghiệm ngày 16/12/2026

**Giữ pilot làm mặc định.** V3 và pilot cùng phát hiện 1/3 ca trong 50 video test mới. Cả hai cùng bỏ sót hai ca của Person12, báo nhầm một lần khi người đó đi bộ và báo thêm một lần sau ngã ngoài khung chấm. Chưa có bằng chứng v3 tốt hơn. Cả hai chỉ thích hợp để tiếp tục thử nghiệm.

[Mở trình xem video trên máy](index.html) · [Kiểm kê 450 tệp](audit.csv) · [Danh sách chia tập](split.csv) · [Quy ước đã dùng](protocol.md)

## Từ 450 tệp đến 234 clip

Dữ liệu RGB VARISHTA-MM50 v5 của Abha Tewari và Dhananjay Kalbande, Sardar Patel Institute of Technology, 2026. [Thông tin nguồn](../../data/manifests/source_info.json). Các ca ngã là mô phỏng. Mốc thời gian do dự án ước lượng qua hình ảnh.

| Nhãn thư mục | Tệp gốc | Bản sao | Chưa rõ | Nhãn Fall | Nhãn No_Fall |
|---|---:|---:|---:|---:|---:|
| Fall | 150 | 21 | 108 | 20 | 1 |
| No_Fall | 300 | 29 | 10 | 0 | 261 |
| Tổng | 450 | 50 | 118 | 20 | 262 |

- Đã kiểm tra checksum, giải mã 400 clip có nội dung tệp khác nhau và trích 93.836 mẫu tư thế ở 10 Hz. [18 cặp hình gần giống](similar.csv) là gợi ý kiểm tra bối cảnh, không coi là 18 bản sao. Không có cặp nào bắc cầu giữa train, validation và test trong danh sách 234 clip.
- Đã rà ảnh mẫu của 400 clip. Mỗi clip được xem qua ảnh phân bố dọc thời gian, sau đó xem dày hơn ở những đoạn cần xác định mốc. Không xem thủ công từng khung hình. Dùng lại 48 nhãn cũ, thêm 8 mốc ngã và 226 clip sinh hoạt theo nhãn gốc có đối chiếu ảnh. Các nhãn mới là sơ bộ. Cần người độc lập rà lại, nhất là khi phân biệt ngồi, quỳ và ngã. Độ phân giải thời gian của ảnh chi tiết cho ca mới xấp xỉ 0,2 giây.
- 118 clip chưa rõ được lưu nguyên trạng, gồm 33 ca gần ghế, 20 ca khuất, 19 ca thiếu bằng chứng, 13 ca nhiều người, 12 ca lặp, 9 ca khó phân biệt với quỳ, 7 ca sai hướng, 3 ca nghi nhầm mã và 2 ca chất lượng chưa chắc chắn. Việc loại ca khó có thể làm số đo lạc quan.
- Trong 282 clip có nhãn, cách ly 48 clip thuộc nhóm có liên hệ với test cũ, trong đó có 7 ca ngã. Dùng seed 37 và ràng buộc người, lượt quay, SHA-256 cùng các liên kết bản sao. Tập test mới chỉ gồm nhóm chưa dùng trong hai pilot trước. Bối cảnh phòng có thể lặp lại giữa các tập.

| Tập | Người theo mã | Fall | No_Fall | Tổng |
|---|---:|---:|---:|---:|
| Train | 24 | 6 | 127 | 133 |
| Validation | 9 | 4 | 47 | 51 |
| Test | 8 | 3 | 47 | 50 |

## Huấn luyện và chọn cấu hình

Giữ nguyên MoveNet SinglePose Lightning v4. Huấn luyện lại bộ phân loại từ 13 đặc trưng tư thế. Hai lớp có tổng trọng số bằng nhau. Trong từng lớp, các clip có mẫu được cho tổng trọng số bằng nhau. So sánh 9 mô hình đã fit ở 21 ngưỡng, tổng cộng [189 cấu hình validation](validation.csv). Dùng HistGradientBoosting có sẵn trong scikit-learn vì môi trường thiếu XGBoost. Chưa thử mạng chuỗi với số sự kiện độc lập nhỏ như vậy.

| Cửa sổ / bước (giây) | Clip có mẫu ngã | Mẫu ngã | Logistic Regression | Random Forest | HistGradientBoosting |
|---|---:|---:|---:|---:|---:|
| 2 / 0,25 | 3 | 12 | 2 đúng, 0 giả | 1 đúng, 0 giả | 1 đúng, 0 giả |
| 2 / 0,1 | 5 | 32 | 1 đúng, 1 giả | 1 đúng, 0 giả | 1 đúng, 1 giả |
| 1 / 0,1 | 5 | 32 | 1 đúng, 3 giả | 1 đúng, 0 giả | 1 đúng, 1 giả |

Mỗi ô thể hiện kết quả ở ngưỡng tốt nhất của từng phương án trên 4 ca validation và 17,89 phút sinh hoạt được chấm điểm. Ưu tiên mức tối đa 1 báo giả/giờ trước khi so số ca phát hiện. Trong thời lượng này chỉ 0 báo giả mới đạt mức đó. Cấu hình thắng còn có 4 cảnh báo ngoài khoảng chấm. [Chi tiết validation](validation.json).

**V3 chọn Logistic Regression, cửa sổ 2 giây, bước 0,25 giây và ngưỡng 0,95.** Trong 133 clip được chia vào train, 132 clip tạo mẫu. Chỉ Trip_n_Fall/Person33, Trip_n_Fall/Person35 và Walk_n_Fall/Person24 đóng góp 12 cửa sổ Fall. Tổng cộng có 9.732 cửa sổ No_Fall. Tăng tần suất có thêm mẫu nhưng không tăng số ca được phát hiện trên validation. [Số mẫu từng clip](train_windows.csv) · [Model và phiên bản thư viện](classifier.json).

## So sánh trên tập test mới

| Chỉ số | Pilot | V3 |
|---|---:|---:|
| Phát hiện | 1/3 | 1/3 |
| Bỏ sót | 2 | 2 |
| Báo giả trong 1.078,6 giây sinh hoạt | 1 | 1 |
| Cảnh báo ngoài vùng chấm | 1 | 1 |
| Precision trong phạm vi chấm | 50% | 50% |
| Recall | 33,3% | 33,3% |
| F1 | 40% | 40% |
| Báo giả/giờ quy đổi | 3,34 | 3,34 |

Mỗi ca chỉ ghép một cảnh báo từ 0,25 giây trước lúc bắt đầu ngã đến 1,5 giây sau mốc chạm. Precision và F1 ở đây chỉ tính báo giả trong khoảng sinh hoạt có nhãn trên clip No_Fall. Nếu cũng tính cảnh báo ngoài vùng chấm là sai thì precision còn 1/3. Không có số âm tính thật theo sự kiện để suy ra accuracy. Có 96,82 giây không nhìn rõ và 6,08 giây không thấy người trên 1.166,04 giây test.

Chỉ có **2 người với 3 ca ngã**. Khoảng Wilson 95% theo ca cho recall là 6,1–79,2%, chỉ mang tính minh họa vì hai ca cùng một người có thể tương quan. Thời lượng ngắn chưa cho phép ước lượng ổn định báo giả theo giờ. Kết quả 4/4 của pilot ở tập cũ không thể so sánh trực tiếp với 1/3 ở tập mới.

### Mở lại bốn clip cần kiểm tra

- [Trip_n_Fall/Person16](../../data/raw/varishta/Trip_n_Fall/Person16/Person16_video.mp4) có mốc chạm khoảng 4,90 giây. Cả hai báo lúc 4,82 giây. Chênh lệch nhỏ hơn độ phân giải ảnh rà nhãn nên không thể khẳng định báo trước khi chạm.
- [Trip_n_Fall/Person12](../../data/raw/varishta/Trip_n_Fall/Person12/Person12_video.mp4) ngã sớm, từ 1,60 đến 2,80 giây. V3 chỉ có hai điểm dự đoán hợp lệ trong vùng chấm, cao nhất khoảng 0,173. Pilot báo lúc 9,03 giây, v3 lúc 9,82 giây khi người đã ngồi sàn. Cả hai bị tính bỏ sót.
- [Walk_n_Fall/Person12](../../data/raw/varishta/Walk_n_Fall/Person12/Person12_video.mp4) ngã từ 8,40 đến 9,40 giây. Trong khoảng chấm có 14 mẫu thấy rõ, 12 mẫu mất một phần và 1 mẫu mất dấu. Không có cửa sổ đặc trưng hợp lệ. Hạ ngưỡng riêng lẻ không thể giải quyết ca này.
- [Walking/Person12](../../data/raw/varishta/Walking/Person12/Person12_video.mp4) người đi xa máy và đổi hướng. Pilot báo nhầm lúc 10,83 giây và v3 lúc 11,33 giây.

Đã phát lại bốn MP4 qua API phân tích của v3 bằng Flask test client, vô hiệu hóa dịch vụ ngoài. Cả bốn chuỗi cảnh báo khớp kết quả từ dữ liệu tư thế. [Bảng từng clip](test_cases.csv) · [Kết quả đầy đủ](test.json).

## Chạy thử và tái lập

Từ thư mục CameraAI, dùng PowerShell để mở v3. Bỏ tham số cuối cùng cùng giá trị của nó để dùng lại pilot.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Web -ModelVersion v3
```

V3 dùng [trọng số riêng](../../models/v3/classifier.joblib), kiểm tra checksum trước khi nạp và không cho sửa nhãn đã chốt qua web. Chạy lại đánh giá và các bài kiểm thử bằng các lệnh sau.

```powershell
.\.venv\Scripts\python.exe -B -m src.retrain_v3 evaluate
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
```

Để tái lập từ đầu, dùng thư mục dự án thử nghiệm riêng trên ổ D với cùng dữ liệu gốc, model pilot, phiên bản thư viện, nhãn cũ và các tệp *-review-*.txt. Các bước prepare và fit từ chối ghi đè khi đã có reports/v3/classifier.json. Giữ nguyên bản đánh giá này.

```powershell
.\.venv\Scripts\python.exe -B -m src.retrain_scan --workers 4
.\.venv\Scripts\python.exe -B -m src.retrain_similarity
.\.venv\Scripts\python.exe -B -m src.retrain_v3 prepare
.\.venv\Scripts\python.exe -B -m src.retrain_v3 fit
.\.venv\Scripts\python.exe -B -m src.retrain_v3 evaluate
```

Các mã trong tệp rà soát lấy hai chữ số cuối từ tên thư mục video. T, W, S tương ứng Trip_n_Fall, Walk_n_Fall, Sit_n_Fall. J, A, B, C, U, D tương ứng Jogging, Sitting, Standing, Walking, Stair_Climbing, Stair_Descending. Dùng subject_id trong bảng chia tập để đối chiếu người.

**Ưu tiên cho vòng sau** là xác minh độc lập 8 mốc mới và nhóm khó, thêm ca ngã có góc quay khác, kiểm tra theo dõi vai/hông khi bị che và bổ sung các tình huống đi xa rồi quay đầu. Khi dùng các lỗi test này để cải tiến, cần một tập đánh giá cuối mới. Chưa kiểm chứng trên webcam vật lý hay trong vận hành dài ngày.
