# Thumbnail Studio 3.2.2

App Windows lấy chữ trên thumbnail YouTube và dịch tiếng Việt miễn phí, không cần tài khoản, API key, DeepL hay ứng dụng dịch khác. Chạy OCR trên máy, dịch nền qua Google Translate và giữ giao diện sáng/icon mới.

## Dùng bản EXE

Mở `ThumbnailStudio.exe` ngay tại thư mục gốc dự án. Giữ thư mục `_internal` cạnh file EXE. Không cần cài Python trên máy chạy.

1. Cột trái gồm ô nhập link, thiết lập OCR, nút xử lý và tiến trình. Cột phải dành cho toàn bộ kết quả, sao chép Excel và xuất CSV. Dán mỗi link một dòng; tối đa 500 link mỗi lượt.
2. Chọn Auto để ưu tiên GPU DirectML, hoặc CPU. Chọn “Chỉ lấy chữ OCR” nếu không muốn gửi chữ đi dịch.
3. Bấm Bắt đầu xử lý hoặc Ctrl+Enter. Sau khi kiểm tra link và xác nhận bỏ qua link trùng/sai (nếu có), app tự xóa toàn bộ link, kết quả và cache của lượt trước rồi tạo lượt mới. STT bắt đầu lại từ 1. Link đã xử lý ở lượt trước vẫn có thể chạy lại trong lượt mới.
4. Bảng có STT, link, chữ gốc, tiếng Việt và trạng thái; giữ nguyên thứ tự link hợp lệ xuất hiện lần đầu, kể cả khi thử lại hoặc hoàn tất khác thứ tự. Có thanh cuộn ngang/dọc.
5. Bấm **Sao chép tất cả → Excel**, rồi Ctrl+V vào ô đầu tiên trong Excel. Clipboard không chèn hàng tiêu đề; gồm các cột STT, YouTube URL, chữ thumbnail, tiếng Việt, trạng thái, lỗi. 10 thumbnail dán thành đúng 10 hàng liên tiếp, không có hàng trống xen kẽ; xuống dòng/tab trong chữ OCR được gộp thành khoảng trắng. Các video chờ/lỗi vẫn giữ vị trí để không lệch hàng. Clipboard dùng một dấu xuống dòng giữa hai thumbnail và không thêm xuống dòng ở cuối.
6. Hai vùng sao chép bên dưới hiển thị toàn bộ chữ gốc và toàn bộ tiếng Việt theo cùng thứ tự, một dòng mỗi thumbnail; chọn video khác không lọc mất danh sách. “Sao chép cột” lấy cả cột, không kèm tiêu đề. Ctrl+C khi bảng đang có focus cũng sao chép toàn bộ bảng.
7. Đóng app là tự xóa link, kết quả và cache phiên, không hỏi xác nhận. Lần mở sau luôn trống. CSV đã xuất và nội dung bạn đã sao chép ra clipboard không bị xóa. Hãy sao chép hoặc xuất trước khi đóng.

Cùng video ở dạng watch, youtu.be, Shorts, live, embed, khác timestamp hoặc tham số chia sẻ vẫn là trùng nếu lặp trong danh sách đang chuẩn bị xử lý. Nút Dán clipboard thay toàn bộ danh sách nhập bằng clipboard, không nối thêm link của lượt trước. Nút Thử lại giữ nguyên lượt hiện tại và dùng chữ OCR có sẵn; không xóa kết quả khác. Cache bản dịch theo nội dung chỉ dùng trong lượt hiện tại và các lần Thử lại. Bắt đầu lượt mới luôn xóa cache cũ. Dán/chỉnh sửa link hoặc hủy cảnh báo kiểm tra chưa xóa dữ liệu; chỉ xóa khi thực sự bắt đầu lượt hợp lệ.

## Dịch miễn phí

Dùng endpoint web không khóa của Google Translate tại `translate.googleapis.com`, nguồn tự phát hiện và đích tiếng Việt. **Đây không phải Google Cloud Translation API chính thức**, không có cam kết dịch vụ/hạn mức ổn định. Endpoint có thể bị giới hạn hoặc thay đổi; khi lỗi, app giữ chữ OCR để bạn thử lại. Không tạo tài khoản, đọc cookie, dùng proxy, đổi danh tính hoặc vượt giới hạn dịch vụ.

Mỗi lần gửi được cách nhau ít nhất 0,6 giây; HTTP 429/5xx thử lại tối đa hai lần, chờ tăng dần hoặc theo Retry-After (tối đa 15 giây). HTTP 403 không tự thử lại. Timeout kết nối/đọc 20 giây, phản hồi giới hạn 256 KB. Văn bản dài được chia thành đoạn tối đa 1200 byte UTF-8, không cắt giữa một ký tự. Chia đoạn có thể làm mất ngữ cảnh; OCR/Google có thể dịch sai chữ cách điệu hoặc câu ngắn trên thumbnail.

Bạn có thể dùng chuột/phím bình thường khi chạy; không cần mở trình duyệt hay phần mềm dịch. Vẫn cần Internet. Bản này không dùng hoặc lấy DeepL API key.

## GPU/CPU và bộ nhớ

RapidOCR PP-OCRv6 small chạy cục bộ, kèm sẵn mô hình ở bản EXE. Auto chọn GPU DirectML tương thích DirectX 12 (Intel/AMD/NVIDIA), chuyển CPU nếu khởi tạo hoặc suy luận GPU lỗi. Bộ chữ hỗ trợ Anh, Việt, Trung, Nhật và nhiều ngôn ngữ Latin.

Mỗi lần chỉ xử lý một ảnh; recognition batch=1; kích thước tối đa 1280x720 và tải tối đa 5 MB. Kết quả/cache dùng SQLite tạm trên đĩa. Worker kết thúc sau lượt để giải phóng RAM. Không có trần RAM cứng, không thể dùng 0 RAM hoặc luôn đạt 100% CPU/GPU. Số đo OCR trước đây trên ảnh thử khoảng 420 MB khi GPU hoặc 146 MB khi CPU; đây không phải giới hạn hoặc benchmark cho mọi máy/ảnh.

## Dữ liệu

Ảnh chỉ tải từ `i.ytimg.com`; không tải video hoặc đọc phụ đề. Chỉ chữ OCR được gửi tới Google, trong query HTTPS mà máy chủ có thể ghi log theo chính sách của họ. App không ghi log toàn bộ URL dịch. Ảnh và link video không gửi tới Google để dịch. Chọn Chỉ OCR nếu không muốn gửi chữ ra ngoài.

SQLite tạm chứa link/chữ/bản dịch/cache bị xóa khi đóng bình thường; dữ liệu tạm có thể còn nếu crash/mất điện. CSV được lưu ở vị trí bạn chọn và có xử lý nội dung có thể bị Excel hiểu thành công thức. App không có telemetry, thông tin đăng nhập hoặc key nhúng sẵn. Bản EXE chưa ký số.

Bảng kết quả phía trên được thu gọn; hai ô tít gốc/tiếng Việt phía dưới chiếm khoảng hai phần ba chiều cao vùng nội dung kết quả. Kích thước cửa sổ tối thiểu được hỗ trợ: 1040×820. Kéo rộng cột/cuộn ngang để đọc các ô dài. Sao chép luôn lấy toàn bộ nội dung, không lấy phần chữ bị giới hạn bởi độ rộng hiển thị.

## Phát triển

Python 3.12 x64 trên Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe prepare_models.py
.\.venv\Scripts\python.exe create_icon.py
.\.venv\Scripts\python.exe app.py
```

File `ThumbnailStudio.exe` tại thư mục gốc được đưa vào Git. Thư mục runtime `_internal` và model ONNX không đưa vào Git; file EXE cần `_internal` đi kèm từ bản build để chạy. `prepare_models.py` sao chép ba mô hình từ wheel RapidOCR đã ghim, ghi SHA-256 vào `models/manifest.json`; không tải riêng mô hình từ dịch vụ bên ngoài.

Kiểm tra:

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe smoke.py
.\.venv\Scripts\python.exe smoke.py --cpu
.\.venv\Scripts\python.exe smoke.py --network
```

Các unit test giả lập mạng. `smoke.py --network` chỉ tải một thumbnail công khai để kiểm tra OCR, không kiểm tra dịch. Kiểm tra dịch thật bằng app cần mạng. Chưa có kiểm thử screen reader hoặc kiểm toán lỗ hổng đầy đủ.

Đóng gói:

```powershell
python build.py
# Chỉ chạy test dữ liệu, không mở bất kỳ cửa sổ app nào:
python build.py --headless-tests
```

Script tạo duy nhất `dist\ThumbnailStudio\ThumbnailStudio.exe`, kèm dữ liệu và giấy phép thư viện. Có thể dùng `--output-root` cho một thư mục xuất khác. Script dừng trước khi build nếu EXE đích đang bị khóa. Giữ nguyên thư mục `_internal` khi phân phối.

## Cấu trúc mã

- `app.py`: giao diện Tk/ttk và vòng đời phiên/hàng đợi.
- `settings.py`: tên/phiên bản, đường dẫn tài nguyên, cấu hình tác vụ.
- `core.py`: chuẩn hóa/deduplicate link, tải thumbnail, SQLite và CSV.
- `network.py`: tải HTTPS có giới hạn, xác thực TLS bình thường, không theo redirect.
- `ocr.py`: mô hình OCR, chọn GPU/CPU và fallback.
- `translator.py`: dịch miễn phí, chia đoạn, hạn tốc độ, retry và cache.
- `worker.py`: nối tải ảnh → OCR → dịch trong tiến trình riêng.

Không lưu `.env`, key, log, SQLite, CSV, `.venv`, build/cache, mô hình hoặc thư mục runtime `_internal` vào Git. File `ThumbnailStudio.exe` tại thư mục gốc là ngoại lệ được theo dõi trong Git. Khi clone, bắt đầu từ README này và build để có đầy đủ runtime.

## Giấy phép thư viện

RapidOCR Apache-2.0; ONNX Runtime MIT; Pillow MIT-CMU; PyInstaller GPL với ngoại lệ. Icon được vẽ bằng mã trong `create_icon.py`. `THIRD_PARTY_NOTICES` trong bản phân phối chứa metadata và giấy phép của thư viện/công cụ phát triển trong môi trường build.
