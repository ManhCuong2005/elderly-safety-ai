# Phát hiện té ngã qua camera

Đồ án theo dõi một người bằng camera của thiết bị đang mở website. Laptop chạy MoveNet SinglePose Lightning v4 và bộ phân loại theo cửa sổ thời gian. Ảnh camera dùng trong RAM của phiên theo dõi. Đăng nhập và lưu lịch sử dùng Supabase, còn suy luận chạy trên máy.

## Chạy lần đầu sau khi clone

Trên Windows x64, chọn thư mục nằm ngoài ổ C (ví dụ ổ D). Mở PowerShell trong thư mục cha và chạy các lệnh sau. Nếu đã có mã nguồn, bắt đầu từ bước `setup.ps1` trong thư mục dự án.

```powershell
git clone https://github.com/ManhCuong2005/elderly-safety-ai.git
Set-Location .\elderly-safety-ai
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
```

1. Tạo dự án Supabase riêng và làm theo [Thiết lập tài khoản và cảnh báo](#thiết-lập-tài-khoản-và-cảnh-báo) để đăng nhập. Thư mục `.secrets` do bước cài đặt tạo trên máy. Telegram là tùy chọn. Giữ khóa riêng ngoài Git.
2. Khởi động phiên bản thử nghiệm mới bằng lệnh bên dưới, mở [CameraAI](http://127.0.0.1:8765/) và đăng ký hoặc đăng nhập. Nhấn `Ctrl+C` trong Terminal để dừng.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Web -ModelVersion v4-motion
```

Kho có sẵn MoveNet, các bộ phân loại ngã và model 5 tư thế. Bạn có thể dùng webcam hoặc chọn MP4/WebM của mình trong **Thử video** ngay sau khi đăng nhập. Video gốc và cache train nằm ngoài Git.

Để phát triển tiếp, có thể tải riêng 5 MP4 kiểm thử từ GMDCSA24 (khoảng 46 MB) và chạy kiểm thử cục bộ. Các bài cần ảnh hoặc video chưa tải sẽ được đánh dấu bỏ qua.

```powershell
.\.venv\Scripts\python.exe -B -m src.download_v4 --demo
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Check
```

Bỏ `--demo` để tải toàn bộ GMDCSA24 (khoảng 1,1 GB). Huấn luyện lại cần thêm dữ liệu theo [báo cáo v4](reports/v4/README.md) và [báo cáo tư thế](reports/posture_static.md).

## Mở demo trên laptop

Tại PowerShell trong thư mục project, chạy:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Web
```

Mở [website tại 127.0.0.1](http://127.0.0.1:8765/) và đăng nhập. Chọn **Camera → Bắt đầu theo dõi** và cấp quyền camera. Đặt laptop cố định, đưa một người vào khung sao cho thấy vai, hông và chân. Hai giây đầu thấy rõ tư thế dùng để làm đầy cửa sổ. Nút **Dừng** giải phóng camera và đóng phiên. Khi rời trang hoặc máy xử lý mất kết nối, phiên kết thúc và buffer được giải phóng.

Hồ sơ từ model đến split, video gốc và mốc nằm trong [model_videos.csv](data/manifests/model_videos.csv). Xem số đo tại [Đánh giá model](reports/model_evaluation.md) và [Kiểm kê dữ liệu](reports/dataset_summary.md).

Lệnh trên dùng pilot. Để thử bản **v4-motion** cho cả camera và thử video, dùng lệnh sau khi chưa khởi động máy chủ.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Web -ModelVersion v4-motion
```

Chọn [clip ngã nghiêng](<data/raw/gmdcsa24/Subject 4/Fall/07.mp4>) hoặc [clip ngồi rồi nằm](<data/raw/gmdcsa24/Subject 4/ADL/15.mp4>). v4-motion phát hiện ngã ở 2,61 giây trong clip thứ nhất và không báo ở clip thứ hai. Trên 87 video, bản thử nghiệm bỏ sót 12/20 ca ngã. [Báo cáo, video mẫu và cách kiểm tra v4](reports/v4/README.md).

### Thử v5.1 trên camera và video

V5.1 dùng lại trọng số Random Forest trong `models/v5` và bộ lọc chuyển động của v5. Cấu hình riêng trong [reports/v5.1](reports/v5.1/classifier.json) yêu cầu một lần đạt ngưỡng 0,60. V5 yêu cầu hai lần liên tiếp đạt 0,80. Cả hai dùng cùng danh sách video huấn luyện.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Web -ModelVersion v5.1
```

Kiểm tra dòng **Sẵn sàng · thử nghiệm v5.1**. Để đổi phiên bản, nhấn **Ctrl+C** trong cửa sổ chạy máy chủ, chạy lại với `-ModelVersion v5` hoặc `-ModelVersion v4-motion` rồi tải lại trang. Khi thử video bằng tài khoản đã liên kết, ứng dụng có thể lưu lịch sử và gửi Telegram.

Trên 87 video test đã dùng ở các lần thử trước, v5.1 phân loại đúng 74 video (85,06%), báo đúng lúc 12/20 ca ngã và báo nhầm ở 5 video, gồm 1/4 clip có cảnh ngủ. Xem [kết quả từng video](reports/v5.1/test_cases.csv) và [notebook](Danh_gia_mo_hinh.ipynb). Kết quả này chưa được xác nhận trên tập dữ liệu mới.

Với dữ liệu đầy đủ, dùng `Evaluate -ModelVersion v5.1` thay cho `Web -ModelVersion v5.1` để chấm lại. Chỉ dùng `Train -ModelVersion v5.1` khi đã có trọng số v5 và chưa có cấu hình v5.1. Lệnh này chọn ngưỡng trên validation và giữ nguyên các cây đã huấn luyện.

### Thử riêng v5 và quay lại v4-motion

Với mô hình v5 đã lưu, chạy lệnh sau và kiểm tra dòng **Sẵn sàng · thử nghiệm v5**. Camera và **Thử video** dùng chung Random Forest và bộ lọc chuyển động. Thử video có thể lưu lịch sử và gửi Telegram nếu tài khoản đã liên kết.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Web -ModelVersion v5
```

Để quay lại, nhấn **Ctrl+C** trong cửa sổ chạy máy chủ, chờ lệnh kết thúc rồi chạy lệnh có `-ModelVersion v4-motion` ở trên. Tải lại trang sau khi đổi phiên bản. Bỏ tham số phiên bản sẽ dùng `pilot`.

Chỉ cần huấn luyện khi chưa có v5. Hai lệnh dưới đây cần dữ liệu huấn luyện và điểm khớp đã trích đầy đủ. Bản demo 5 video không đủ để huấn luyện lại.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Train -ModelVersion v5
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Evaluate -ModelVersion v5
```

V5 dùng cách chia tập của v4, chọn ngưỡng trên validation và kiểm tra thời điểm cảnh báo trên test. Lệnh Train dừng nếu đã có trọng số v5. Lệnh Evaluate đọc mô hình trong `models/v5` và cập nhật kết quả trong `reports/v5`.

Trên cùng 87 video kiểm thử, [v5](reports/v5/test.json) phát hiện đúng thời điểm 3/20 ca ngã và [v4-motion](reports/v4/guarded_test.json) phát hiện 8/20 ca. Mỗi bản báo sai 3 lần trong các đoạn bình thường. Cả hai còn bỏ sót nhiều ca. Đây là kết quả thử nghiệm trên dữ liệu đã dùng để so sánh mô hình trước đó.

### Thử video và xem tư thế

Để thử một video trên máy, mở **Thử video**, chọn MP4 hoặc WebM, rồi bấm **Phân tích video**. Giới hạn mỗi tệp là 128 MiB, 90 giây, 4K và khoảng 60 khung hình/giây. Kết quả cho biết model có cảnh báo hay thiếu dữ liệu tư thế và cho phép bấm mốc để tua. Tệp chỉ được gửi tới máy xử lý localhost. Ứng dụng không đưa tệp vào dữ liệu huấn luyện. Nếu tệp giống byte với một video train, giao diện sẽ báo. Bản cắt hoặc mã hóa lại có thể có checksum khác.

**Đứng, Ngồi, Nằm, Cúi người và Ngồi xổm** là các nhãn phụ dưới khung hình, dùng chung cho Camera và Thử video. Màu xanh đậm đánh dấu tư thế hiện tại. Sau khi phân tích video, chọn một tư thế có mốc thời gian để dừng ở lần đầu nhận diện. Khi có **Nghi té ngã**, viền và cảnh báo chuyển đỏ, không tư thế nào được tô sáng. Mốc bên dưới vẫn cho phép tua lại.

Bộ phân loại tư thế chỉ dùng các khớp của một ảnh. Có thể nhận diện tư thế khi bộ theo dõi ngã đang tích lũy dữ liệu hoặc chưa đủ điểm để chấm ngã. Tư thế không thay đổi quyết định cảnh báo, lịch sử hay Telegram. Huấn luyện lại tại máy này bằng `powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Posture`. [Dữ liệu, kết quả và giới hạn](reports/posture_static.md)

## Thiết lập tài khoản và cảnh báo

Trong Supabase, bật **Data API**, rồi chạy toàn bộ [schema.sql](supabase/schema.sql) trong **SQL Editor**. Trong **Authentication → URL Configuration**, đặt **Site URL** thành `http://127.0.0.1:8765` để liên kết xác nhận email quay về web local. Khi triển khai, thay bằng URL HTTPS của web.

Với project đã cấu hình, chạy lại [schema.sql](supabase/schema.sql) một lần để bổ sung nguồn và ảnh trong lịch sử. Các bản ghi có từ trước khi thêm nguồn được gắn nhãn **Camera**.

Lưu cấu hình phía máy chủ vào `.secrets/supabase.json`.

```json
{
  "project_url": "https://xxxxx.supabase.co",
  "publishable_key": "sb_publishable_...",
  "secret_key": "sb_secret_..."
}
```

Lưu `{"bot_token": "..."}` vào `.secrets/telegram.json` và khởi động lại web. Giữ `.secrets` ngoài Git. Khi triển khai có thể dùng `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `SUPABASE_SECRET_KEY`, `TELEGRAM_BOT_TOKEN` và một `CAMERAAI_SESSION_SECRET` ngẫu nhiên ở phía máy chủ. Với cấu hình local mặc định, khởi động lại web sẽ yêu cầu đăng nhập lại.

Để xác nhận bằng mã, giữ bật **Confirm email**, mở **Authentication → Email → Templates → Confirm sign up** và dán nội dung [mẫu email xác nhận](supabase/confirmation-email.html) vào phần nội dung thư. Đặt tiêu đề **Mã xác nhận CameraAI**. Mẫu gửi mã `{{ .Token }}` từ 6 đến 10 chữ số theo cấu hình Supabase. Sau khi đăng ký, nhập đầy đủ mã trong CameraAI để xác nhận và đăng nhập. Có thể gửi lại mã khi hết thời gian chờ. Người đã nhận liên kết xác nhận cũ vẫn có thể mở liên kết rồi đăng nhập.

Để gửi email đăng ký cho người ngoài nhóm Supabase, cấu hình [SMTP riêng](https://supabase.com/docs/guides/auth/auth-smtp). Nếu Supabase báo lỗi ở bước gửi email, mở **Logs → Auth** và xem yêu cầu `/signup` hoặc `/resend` gần nhất để biết lỗi từ SMTP, mẫu thư hoặc cơ sở dữ liệu. [Chẩn đoán lỗi Supabase Auth](https://supabase.com/kb/troubleshooting/resolving-500-status-authentication-errors-7bU5U8)

Trong **Tôi → Tài khoản & Telegram**, tạo liên kết, mở bot và bấm **Start**. Quay lại CameraAI, bấm **Kiểm tra kết nối** rồi **Xác nhận liên kết** khi thấy đúng tài khoản. Một chat Telegram chỉ liên kết với một tài khoản CameraAI. Dùng một máy chủ CameraAI cho mỗi bot và tắt webhook Telegram nếu đã cấu hình webhook trước đó.

Tại cùng trang, bạn có thể sửa tên hiển thị, xem trước và lưu hoặc gỡ ảnh đại diện, và đổi mật khẩu bằng mật khẩu hiện tại. Ảnh JPG, PNG, WebP tối đa 5 MiB được cắt giữa thành ảnh JPEG 256 × 256. Máy chủ dùng `SUPABASE_SECRET_KEY` để tạo kho riêng `cameraai-avatars` trong lần lưu ảnh đầu tiên và chỉ trả ảnh cho tài khoản đang đăng nhập sở hữu ảnh đó. Hai tệp GSAP và ScrollTrigger 3.13.0 trong `web/vendor/` chạy hiệu ứng cuộn lịch sử cục bộ và giữ thông báo giấy phép của [GSAP](https://gsap.com/standard-license/).

Camera trực tiếp lưu một ảnh JPEG tại mỗi mốc **Nghi té ngã** vào lịch sử của tài khoản đã mở phiên. Bot gửi ảnh và giờ cảnh báo tới chat đã liên kết. Nếu không tạo được ảnh hoặc Telegram từ chối ảnh, bot gửi tin chữ thay thế. **Tôi → Lịch sử cảnh báo** nhóm sự kiện theo ngày, hiện giờ Việt Nam và cho phép chọn ngày hoặc chuyển trang. Khi **Thử video** phát hiện nghi té ngã, bot gửi một ảnh ở mốc cảnh báo đầu tiên với nhãn **[THỬ VIDEO]** và lưu một mục lịch sử có nguồn **Thử video**, kể cả khi Telegram chưa kết nối hoặc gửi lỗi. Web hiển thị kết quả phân tích và trạng thái gửi ảnh. [Telegram Bot API](https://core.telegram.org/bots/api#sendphoto)

Trong **Tôi → Cài đặt camera**, bạn có thể bật **Báo khi không thấy người** và chọn thời gian chờ từ 10 đến 3600 giây. Tính năng tắt sẵn. Mốc mặc định là 60 giây, với đề xuất 30 giây cho góc rộng và 180 giây cho góc hẹp. Sau khi camera đã thấy người, một lần vắng mặt liên tục đủ lâu sẽ chụp ảnh JPEG tại thời điểm cảnh báo, lưu ảnh trong mục **Không thấy người** của lịch sử và gửi ảnh kèm thông báo tới Telegram đã liên kết. Camera phải tiếp tục theo dõi và thấy người quay lại trước khi gửi cảnh báo cho lần rời khung hình tiếp theo. Với dự án Supabase đã tạo từ trước, chạy lại [schema.sql](supabase/schema.sql) trong **SQL Editor** để bổ sung phần cài đặt và loại cảnh báo mới.

Ảnh từ **Camera** và **Thử video** hiện trong lịch sử riêng của tài khoản. Bấm vào ảnh thu nhỏ để xem kích thước đầy đủ.

## Chuẩn bị lại từng bước

Sau khi dọn dữ liệu còn 151 MP4 VARISHTA và 160 MP4 GMDCSA24. Các bước dưới đây dành cho quy trình VARISHTA cũ. Khi cần khôi phục video, lấy nhóm tương ứng trong [GitHub Release VARISHTA-MM50 v5](https://github.com/ManhCuong2005/elderly-safety-ai/releases/tag/varishta-mm50-v5) và giữ cấu trúc `data/raw/varishta/`. Lệnh `Download -All` sẽ tải lại cả các video đã dọn.

Chạy từng lệnh từ thư mục project. Cách gọi PowerShell bên dưới áp dụng execution policy cho tiến trình lệnh. Python 3.12.10 x64 portable nằm trong `.tools` và mọi package chạy trong `.venv`. Phiên bản đầy đủ nằm trong [requirements.lock.txt](requirements.lock.txt).

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\setup.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Model
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Catalog
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Download
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Inventory
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Sheets
```

`Download` mặc định lấy 18 clip đợt đầu của 6 người, đủ 9 nhóm nếu nguồn phục vụ. Thêm `-All` để lấy toàn bộ RGB và metadata theo từng file. Dùng `-Video 'Trip_n_Fall/Person33'` để lấy một clip và metadata của nó. Với thư mục gốc `Person10` và `Person11`, tên file thực lần lượt là `Person51` và `Person52`. Manifest lưu cả mã thư mục và mã đối chiếu từ bảng nguồn. Tải lại sẽ so kích thước và checksum đã lưu, thử tiếp tục file dở nếu nguồn hỗ trợ. File tải dở ở `.cache/downloads`. Nguồn gốc, tên gốc, phiên bản và SHA-256 ở [download_manifest.csv](data/manifests/download_manifest.csv).

Kaggle cấp quyền công khai trong lần tải đã chạy. Nếu nhận HTTP 401/403, mở trang dataset bằng tài khoản của bạn, kiểm tra quyền hoặc điều khoản, và đặt credential vào `.secrets/kaggle.json` hoặc `.secrets/access_token`. Có thể dùng `KAGGLE_API_TOKEN` hoặc cặp `KAGGLE_USERNAME` và `KAGGLE_KEY` của phiên PowerShell. Giữ `.secrets` ngoài Git và ngoài gói bàn giao.

Các mốc đã rà lưu bằng giây trong [confirmed.json](data/annotations/confirmed.json) kèm checksum, mã người, nhãn nguồn và căn cứ quan sát. Với ca ngã, mốc chạm là khung đầu có tiếp xúc chịu tải quan sát được, ví dụ tay chống sàn. Khung đối chiếu nằm ở `data/review/`. Trạng thái `review` giữ clip cho lần rà tiếp theo. Kiểm kê đánh dấu bản trùng hoặc file lỗi theo manifest và giữ file gốc tại chỗ.

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Split
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Extract
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Train
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Evaluate
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Check
```

`Split` chạy lại được với cùng danh sách đủ điều kiện. Sau khi đã xem kết quả test, dùng `Split -Rebuild -FreshTest` khi có thêm nhãn từ người mới. Lệnh sẽ giữ người của test trước ở ngoài đợt mới và chọn test từ mã người chưa tham gia split trước. `Extract -IncludeReview` đo độ phủ tư thế của cả clip đang rà. `Web` đọc model có sẵn và khởi động độc lập với các bước tải và train.

## Dữ liệu đi qua model

1. PyAV đọc PTS, chọn frame theo nhịp 10 Hz và áp dụng góc xoay. Hai video pilot ngang sai metadata có góc sửa ghi tại [overrides.json](data/review/overrides.json). MoveNet v4 giữ nguyên trọng số, nhận ảnh RGB 192 × 192 có viền và trả 17 điểm. Pipeline bỏ phần viền khi đổi điểm về tọa độ pixel theo chiều ảnh gốc đã xoay. Cache `data/processed/` ghi PTS, kích thước, tọa độ, độ tin cậy, trạng thái quan sát và khóa gồm checksum, phiên bản runtime và cấu hình.
2. Mỗi khoảng 0,25 giây lấy tối đa hai giây quá khứ. Khi mất dấu, phiên báo không nhìn rõ. Sau khoảng trống trên 0,36 giây hoặc tọa độ nhảy quá 0,9 chiều dài thân khi bắt lại dấu, cửa sổ phải tích lũy lại. Khoảng mất dấu ngắn làm giảm đặc trưng độ phủ tư thế. Mô hình dùng độ hạ, vận tốc của vai và hông, độ nghiêng và biến đổi thân, chiều cao biểu kiến, độ phủ khớp và dịch chuyển ngang. Chuẩn hóa dịch chuyển bằng chiều dài thân ở phần đầu cửa sổ. Cờ thiếu và giá trị thiếu được giữ cho bộ điền dữ liệu.
3. Cửa sổ Fall cần giao với đoạn mất thăng bằng đến chạm ít nhất 0,20 giây hoặc 75% đoạn với ca ngắn hơn. Cửa sổ có thể kết thúc tới 0,75 giây sau chạm. Cửa sổ No_Fall phải nằm trọn trong một khoảng đã xác nhận. Khoảng ranh giới và phần nằm lâu sau ngã được bỏ qua khi tạo mẫu. Thứ tự đặc trưng và cấu hình lưu cùng classifier. `data/processed/train_windows.csv` cho tra lại mẫu train và thời điểm kết thúc.
4. Seed 37 chia theo người trước khi tạo cửa sổ, giữ cùng lượt quay và checksum trong một nhóm. Mã người thiếu hoặc mâu thuẫn nằm ngoài split. Logistic Regression và Random Forest nhận cùng đặc trưng. Imputer và scaler được fit trên train. Ngưỡng chọn trên validation, ưu tiên recall với mục tiêu 1 báo giả/giờ ADL. Khi video ADL quá ngắn để có ngưỡng bắt được ca trong mục tiêu đó, dùng số báo giả quan sát nhỏ nhất cho phép phát hiện trên validation làm ngân sách chung. Hai dự đoán liên tiếp vượt ngưỡng tạo một cảnh báo. Có thời gian reset 0,75 giây và khoảng cách tối thiểu 3 giây giữa hai báo.
5. Replay xử lý frame nối tiếp qua cùng engine dùng cho camera. Tại thời điểm đang phát, giao diện dùng kết quả mới nhất có timestamp không vượt quá thời gian video. Test dùng cấu hình đã chốt. Cảnh báo đầu trong khoảng từ 0,25 giây trước mất thăng bằng đến 1,5 giây sau chạm được ghép với sự kiện. Độ trễ âm nghĩa là cảnh báo trước mốc chạm.

Lệnh `Check` thử đường dẫn ngoài project, người/lượt quay/checksum giữa các tập, tính nhân quả, mất dấu, đánh giá sự kiện và đóng phiên. Với model và split có sẵn, kiểm tra lấy lại một clip test thật từ MP4, đối chiếu đặc trưng giữa giải mã mới và cache với sai số tuyệt đối 1e-7, rồi so timestamp, trạng thái và cảnh báo API replay. Kết quả kiểm tra Chrome và backend nằm trong [verification.md](reports/verification.md).

## Điện thoại cùng Wi-Fi

Camera của trình duyệt cần ngữ cảnh an toàn. Laptop truy cập qua localhost. Điện thoại kết nối vào địa chỉ HTTPS của laptop với chứng chỉ có SAN khớp địa chỉ IP và được điện thoại tin cậy. Đặt file PEM và private key trong `.secrets` của project. Chọn IPv4 riêng của laptop trên Wi-Fi và khởi chạy:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\run.ps1 Web -HostAddress 192.168.1.20 -Cert .secrets/lan.pem -Key .secrets/lan-key.pem
```

Trên điện thoại mở `https://192.168.1.20:8765/` với IP thực của laptop, bấm **Bắt đầu theo dõi**, cấp quyền camera và dùng **Đổi camera** nếu có nhiều camera. HTTP tới IP LAN thường thiếu quyền truy cập camera. **Thử video** được phục vụ qua localhost. Thiết bị thật và chứng chỉ của mạng chấm cần được xác nhận tại chỗ. [MDN về quyền camera và HTTPS](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia)

## Nguồn

- VARISHTA-MM50 của Abha Tewari và Dhananjay Kalbande, Sardar Patel Institute of Technology, 2026. Danh mục tải ghim Kaggle API v5. Trang Kaggle ghi CC0, README trong dữ liệu ghi CC BY 4.0. Project giữ attribution theo README và các video gốc trong workspace để kiểm tra và demo. Ca ngã trong dataset là mô phỏng được giám sát. [Kaggle VARISHTA-MM50](https://www.kaggle.com/datasets/abhatewari22/varishta-mm50-organized)
- MoveNet SinglePose Lightning v4, bản TFLite float16, Apache 2.0. Nguồn và checksum tại [movenet.json](models/movenet.json). [Model Google trên Kaggle](https://www.kaggle.com/models/google/movenet/tflite/singlepose-lightning-tflite-float16/1) · [Hướng dẫn TensorFlow](https://www.tensorflow.org/hub/tutorials/movenet)
