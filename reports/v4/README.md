# Thử nghiệm phát hiện ngã và phân biệt nằm ngủ

Chạy trong PowerShell tại thư mục CameraAI. Bản thử nghiệm dùng chung bộ phân loại cho camera và chức năng **Thử video**.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Web -ModelVersion v4-motion
```

Mở [CameraAI trên máy](http://127.0.0.1:8765/). Kiểm tra dòng **Sẵn sàng · thử nghiệm v4-motion**. Khi bỏ tham số phiên bản, máy chủ dùng pilot. Nếu tài khoản đã liên kết Telegram, thao tác thử trên giao diện có thể gửi cảnh báo và lưu lịch sử.

## Các tệp có thể kiểm tra

| MP4 gốc của người số 4 | Nhãn của tác giả | Kết quả v4-motion |
|---|---|---|
| [ADL/08](<../../data/raw/gmdcsa24/Subject 4/ADL/08.mp4>) | Ngủ rồi ngồi dậy | Không báo |
| [ADL/10](<../../data/raw/gmdcsa24/Subject 4/ADL/10.mp4>) | Đi rồi nằm trên giường | Không báo |
| [ADL/15](<../../data/raw/gmdcsa24/Subject 4/ADL/15.mp4>) | Ngồi rồi nằm | Không báo |
| [ADL/16](<../../data/raw/gmdcsa24/Subject 4/ADL/16.mp4>) | Ngồi tháo kính rồi nằm | Không báo |
| [Fall/07](<../../data/raw/gmdcsa24/Subject 4/Fall/07.mp4>) | Đi rồi ngã nghiêng | Phát hiện lúc 2,61 giây |
| [Fall/02](<../../data/raw/gmdcsa24/Subject 4/Fall/02.mp4>) | Ngã từ giường xuống sàn | Phát hiện lúc 2,21 giây |
| [Fall/08](<../../data/raw/gmdcsa24/Subject 4/Fall/08.mp4>) | Ngồi rồi ngã ngửa trên giường | Bỏ sót |
| [ADL/05](<../../data/raw/gmdcsa24/Subject 4/ADL/05.mp4>) | Hít đất | Báo sai lúc 4,51 giây |

## So sánh trên cùng 87 video

| Phiên bản | Ngã phát hiện / 20 | Bỏ sót | Cảnh báo sai trong 67 video bình thường | Cảnh báo ngoài khoảng chấm | Clip có cảnh ngủ bị báo / 4 |
|---|---:|---:|---:|---:|---:|
| pilot | 4 | 16 | 15 | 1 | 1 |
| v3 | 3 | 17 | 15 | 1 | 1 |
| v4 | 2 | 18 | 1 | 0 | 0 |
| v4-balanced | 16 | 4 | 30 | 1 | 2 |
| **v4-motion** | **8** | **12** | **3** | **0** | **0** |

Đếm số lần cảnh báo trong 1.273,06 giây hoạt động bình thường. Một clip có thể báo nhiều lần. Ba lần báo giả còn lại ở hai clip hít đất và một clip đi cầu thang. v4-motion phát hiện 7/17 ca GMDCSA24 và 1/3 ca VARISHTA. Có 10 clip pilot không sinh dự đoán, gồm hai clip có cảnh ngủ. v4-motion có dự đoán ở cả 87 clip.

Ở ADL/08, pilot báo hai lần sau khi người đã ngồi dậy. Ba clip còn lại không tái hiện báo giả của pilot lúc nằm xuống. Cả bốn clip chỉ thuộc một người. Chưa kiểm tra được đúng clip người dùng gặp lỗi. Để đánh giá tiếp cần video độc lập ở góc camera thực tế, gồm cả nằm chủ động, trở mình, ngồi nhanh, ngã khỏi giường và ngã chậm.

**Giới hạn**. v4-balanced và v4-motion được thử sau khi xem kết quả test đầu tiên. Tham số chọn bằng validation, nhưng các so sánh tiếp theo mang tính thăm dò. Nên giữ riêng một tập mới theo người và bối cảnh để đánh giá độc lập. Chưa dùng làm thiết bị cảnh báo an toàn.

Xem các lần báo trong [pilot, v3, v4](test_cases.csv), [v4-balanced](balanced_test_cases.csv) và [v4-motion](guarded_test_cases.csv). [Kết quả chi tiết từng nguồn](guarded_test.json).

## Nguồn và cách chia dữ liệu

Đã giữ 151 MP4 cũ từng phục vụ huấn luyện các phiên bản và mô hình tư thế. [Nhật ký dọn 299 tệp](removed_varishta.csv) ghi đường dẫn, số byte và SHA-256. Đã bỏ 7.548.053.698 byte MP4 cũ, gồm 33 file validation và 50 file test v3. Các mốc và dữ liệu khớp cơ thể đã trích trong `data/processed/audit_v3` vẫn được dùng để đánh giá. 83 MP4 này cần tải lại nếu muốn xem bản gốc hoặc trích tư thế lại từ đầu.

Đã lấy 160 MP4 mới (1.109.791.938 byte), gồm 79 ca ngã và 81 clip bình thường, từ [GMDCSA24](https://github.com/ekramalam/GMDCSA24-A-Dataset-for-Human-Fall-Detection-in-Videos/tree/5abac7693229900cf80f722e878fbb119211fc1c) của E. Alam, A. Sufian, P. Dutta, M. Leo và I. A. Hameed. [Bản lưu Zenodo](https://doi.org/10.5281/zenodo.12921216) · [Giấy phép trong kho](../../data/raw/gmdcsa24/LICENSE) · [Nguồn và SHA-256](downloads.csv). Tệp được đối chiếu với Git blob, kiểm tra trùng, đọc nhãn thời gian và trích tư thế bằng MoveNet. Chưa có chuyên gia duyệt thủ công từng video.

| Tập | VARISHTA | GMDCSA24 | Ngã | Bình thường | Trong đó có cảnh ngủ | Tổng |
|---|---:|---:|---:|---:|---:|---:|
| Train | 133 | 80 (người 1, 2) | 47 | 166 | 7 | 213 |
| Validation | 51 | 43 (người 3) | 25 | 69 | 3 | 94 |
| Test | 50 | 37 (người 4) | 20 | 67 | 4 | 87 |

[Danh sách chia tập](split.csv) · [Nhãn của nguồn mới](external.csv) · [Số cửa sổ theo video](balanced_train_windows.csv). 212/213 video train có đặc trưng dùng được, 45/47 ca ngã tạo 409 cửa sổ dương. S2/Fall/08 và S2/Fall/11 chỉ có cửa sổ âm hợp lệ. S2/ADL/12 không sinh được cửa sổ. 30.222 cửa sổ âm bao gồm cả trước lúc ngã. Các cửa sổ có thể chồng lấn. Mỗi lớp được cân bằng tổng trọng số, các clip có cảnh ngủ được nhân trọng số 6 trước khi cân bằng.

## Mô hình và cách chấm

Giữ nguyên MoveNet. Bộ phân loại học thêm chuyển động hông, vai, thân người và sự thay đổi theo thời gian. v4-motion dùng trọng số HistGradientBoosting của v4-balanced. Yêu cầu hông và vai cùng đi xuống ít nhất 30% chiều dài thân tham chiếu trong 0,19–0,55 giây và độ hạ trung bình ít nhất 18%. Cần hai điểm liên tiếp đạt 0,975. Quy tắc này có thể bỏ sót ngã chậm hoặc ngã từ tư thế ngồi. [Cấu hình](guarded.json) · [Các ngưỡng đã thử trên validation](guarded_validation.csv).

Với GMDCSA24, dùng lần bắt đầu ngã đầu tiên. Khoảng tính đúng từ 0,25 giây trước đến 2,25 giây sau mốc đó. S4/Fall/15 thiếu mốc bắt đầu nên dùng cuối đoạn ngồi 1,7 giây. S2/Fall/10 có hai pha liên tiếp được tính chung. VARISHTA dùng từ 0,25 giây trước khi bắt đầu đến 1,5 giây sau lúc chạm. Mỗi ca tính đúng tối đa một lần.

Các lệnh chạy lại đánh giá từ thư mục gốc của dự án dùng đúng mô hình đã lưu.

```powershell
.\.venv\Scripts\python.exe -B -m src.retrain_v4 test
.\.venv\Scripts\python.exe -B -m src.retrain_v4 balanced-test
.\.venv\Scripts\python.exe -B -m src.guarded_v4
```

Quy trình tạo mới theo thứ tự là `src.download_v4`, `src.prepare_v4`, `src.retrain_v4 train`, `src.retrain_v4 balanced`, `src.guarded_v4`. Yêu cầu giữ dữ liệu v3, cache tư thế và model cũ. Bước train từ chối ghi đè thí nghiệm đã chốt.
