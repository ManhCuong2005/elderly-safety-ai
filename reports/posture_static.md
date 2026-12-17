# Nhận diện tư thế từ một ảnh

Bộ phân loại phụ nhận điểm khớp của một người từ MoveNet. Mỗi mẫu là **một ảnh riêng**. Mô hình không dùng trình tự, vận tốc hoặc tư thế trước đó. Một ảnh đang bước có thể hiện Đứng. Nằm không xác nhận người đó đang ngủ.

Từ vai, hông, gối và cổ chân, [mã nhận diện](../src/posture.py) tính 15 đặc trưng, gồm độ nghiêng thân, độ cao tương đối, góc khớp và khoảng cách hai chân. Logistic Regression đa lớp học với trọng số cân bằng. Mô hình loại những tư thế không phù hợp với hình học quan sát được. Chỉ hiện nhãn khi điểm gốc ít nhất 0,08 và tỷ trọng trong các lớp còn phù hợp ít nhất 0,65. Thiếu khớp hoặc không đủ điểm thì trả về chưa rõ. Các ngưỡng này dùng riêng cho hiển thị tư thế.

Cả camera, phân tích video và phát lại dùng cùng hàm `tracked_frame`. Bộ nhận diện ngã chạy trước. Khi cảnh báo đang bật, phần tư thế không được phép ghi đè trạng thái. Tên tư thế không được đưa vào mô hình ngã. Giữ nguyên mô hình và ngưỡng báo ngã của phiên được chọn.

## Kết quả thực nghiệm

| Tư thế | Mẫu đã học | Mẫu kiểm tra | Đúng | Nhầm | Chưa rõ |
|---|---:|---:|---:|---:|---:|
| Đứng | 572 | 218 | 216 | 0 | 2 |
| Ngồi | 598 | 338 | 277 | 32 | 29 |
| Nằm | 49 | 66 | 41 | 0 | 25 |
| Cúi người | 52 | 15 | 11 | 2 | 2 |
| Ngồi xổm | 345 | 50 | 45 | 5 | 0 |
| Tổng | 1.616 | 687 | 590 | 39 | 58 |

250 trong 1.866 mẫu huấn luyện thiếu khớp hợp lệ nên được bỏ qua. Số liệu kiểm tra gồm cả ảnh không sinh được nhãn. Đây là đánh giá nội bộ của bộ phân loại tư thế. Các ảnh cùng video có tương quan. Đã xem một số kết quả để điều chỉnh đặc trưng và quy tắc nên không dùng bảng này làm ước lượng độc lập về hiệu quả ngoài thực tế.

- Có 25 mẫu ngồi bị nhầm thành ngồi xổm. Với ảnh squat chụp ngang tại Zenodo, kết quả đúng 44/45. Ở nhóm 5 ảnh squat khác góc và bối cảnh của Ogbuitepu, chỉ 1/5 đúng.
- Kiểm tra thêm trên người thứ 3 của GMDCSA24 sau khi chốt cấu hình, ngoài 687 mẫu trên. Đứng đúng 107/120, ngồi 140/181, cúi 11/11, nằm 4/24. 20 ảnh nằm còn lại không đủ dữ liệu để hiện nhãn.
- Trên giao diện, khi có cảnh báo, chữ **Nghi té ngã** luôn được ưu tiên. Tỷ lệ trên không đo khả năng phát hiện ngã.

## Nguồn và khả năng chạy lại

- VARISHTA-MM50 v5 dùng các ảnh tư thế đã trích ở `data/processed/audit_v3`. 10 người train và 4 người kiểm tra theo danh sách cũ. [GMDCSA24](https://github.com/ekramalam/GMDCSA24-A-Dataset-for-Human-Fall-Detection-in-Videos) dùng các đoạn sinh hoạt bình thường của người 1, 2 để train, 4 để kiểm tra và 3 để kiểm tra bổ sung. [Mốc chọn ảnh](../src/posture_samples.py).
- [Google ML Kit](https://github.com/googlesamples/mlkit/blob/master/android/vision-quickstart/app/src/main/assets/pose/fitness_pose_samples.csv) dùng 225 mẫu `squats_down` trong `data/raw/static_pose/google_squats.csv`, lưu từng dòng với xuống dòng LF. Lấy tọa độ 2D tương ứng 17 điểm MoveNet, bỏ chiều sâu.
- Christopher Teng, [Squat Dataset](https://doi.org/10.5281/zenodo.17558630), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Dùng ảnh gốc nhóm Good của hai thư mục train và test. Chọn 20 ảnh mỗi 170 mục từ train và 15 ảnh mỗi 110 mục từ test theo thứ tự ZIP, lần lượt 120 và 45 ảnh. Giữ số trong tên gốc, định dạng bốn chữ số dưới `data/raw/static_pose/zenodo`. Đã kiểm tra trùng SHA-256. Không có mã người để xác minh tách người tuyệt đối.
- Patrick O. Ogbuitepu, [AI-Driven Posture Analysis & Fall Detection Dataset](https://huggingface.co/datasets/pat2echo/fall-detection-posture-classification/tree/5c075333e557e43cbcb42306fc4475201a625982/train/pose), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Dùng 11 ảnh tĩnh gốc trong `data/raw/static_pose` để kiểm tra, giữ tên ảnh. Cả hai nguồn ảnh được chuyển thành điểm khớp bằng MoveNet khi train hoặc chấm.

Chạy `scripts/run.ps1 Posture` với dữ liệu trên máy. [Trọng số xuất ra](../models/posture_static.json) dùng trực tiếp khi khởi động lại máy chủ. [Số liệu chi tiết](posture_static.json). Các ảnh và cache gốc nằm ngoài Git. Không cần tải thêm video cho phần tư thế.
