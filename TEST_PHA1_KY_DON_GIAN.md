# Case test Pha 1 — Ký đơn giản (K1, K2)

Đã build backend; frontend chỉ cần nạp lại trang (Cmd+Shift+R để bỏ cache JS). Đăng nhập một tài khoản thường (không cần kết nối Google).

| # | Luồng | Bước | Kết quả mong đợi |
|---|---|---|---|
| 1 | Bàn giao NVL | Mở `/production/handovers`, phiếu nháp → để trống "Tên người ký" | Nút "Xác nhận và ký" bị khóa |
| 2 | Bàn giao NVL | Tên "A", vẽ nét ký, ký cấp | Phiếu chuyển "Chờ bàn giao"; phiếu hiển thị tên A |
| 3 | Bàn giao NVL | Ký nhận với tên "A" (thử cả " a ", "A  ") | Bị chặn: "Người nhận không được trùng người cấp" |
| 4 | Bàn giao NVL | Ký nhận với tên "B" | Thành công, trạng thái "Đã nhận" |
| 5 | Bàn giao NVL | Sau khi bấm xác nhận, đổi tên rồi ký | Phải xác nhận lại (token bị xóa), không lỗi 422 khó hiểu |
| 6 | Bàn giao NVL | Sửa giờ/ghi chú phiếu đã ký (ký sửa) với tên bất kỳ | Thành công, có yêu cầu tên |
| 7 | Phiếu mẫu | **Xem mục "Chi tiết case 7, 8, 18" bên dưới** (nhiều bước) | — |
| 8 | Phiếu mẫu | Xem mục "Chi tiết case 7, 8, 18" bên dưới | — |
| 9 | QC mapped | Nhập phiếu QC theo template, để trống tên | Nút "Áp dụng" khóa |
| 10 | QC mapped | Nhập tên, ký, Áp dụng, Lưu | Lưu được; PDF hiển thị tên người ký đã nhập |
| 11 | QC mapped | Mở phiếu cũ (ký bằng Google trước đây) | Vẫn xem được, PDF hiện tên cũ; bấm "Sửa nội dung" bắt ký lại (không 403) |
| 12 | QC mapped | Sửa phiếu mới, giữ nét ký, đổi sang tên khác | Báo lỗi/yêu cầu ký lại, không lưu ngầm |
| 13 | QC legacy | Phiếu QC không theo template (form cũ) | Vẫn lưu bình thường |
| 14 | Google | Tài khoản chưa kết nối Google: thực hiện cases 2, 4, 10 | Ký được, không báo "cần kết nối Google" |
| 15 | Drive | Hoàn tất phiếu QC có tài khoản Google đã kết nối | Xuất PDF/Drive như trước |
| 16 | API | `curl` confirm-signature không có `signer_name` | 422 "Hãy nhập tên người ký" |
| 17 | API | Confirm với tên "A" rồi gửi sign với tên "B" | 422 |
| 18 | Gợi ý tên | Ký xong, mở lại | Datalist gợi ý tên đã ký; ô mặc định trống |

## Lưu ý / điểm cần bạn quyết
- Case 7: chặn "cùng tên ký 2 vị trí" chỉ áp dụng khi mapping template có khai báo `signatures`. Template mặc định kỹ thuật + QC vẫn cho cùng tên. Muốn chặn mọi trường hợp cần đổi (thay đổi nghiệp vụ).
- `qc/forms.js` (biểu mẫu legacy) chưa yêu cầu tên người ký.
- Cookie `napaco_google_proof` vẫn được set khi đăng nhập Google (vô hại, không còn dùng để ký).
- Test tự động: 65 pass / 17 fail ở 7 file liên quan; 17 fail đã có sẵn trên HEAD (không do pha này). 3 file `frontend/qc/tests/*.cjs` có thể cần cập nhật mock do dialog thêm ô tên.

## Chi tiết case 7, 8, 18 — Phiếu mẫu (màn "Kiểm mẫu trước chạy")

**Điều kiện:** có sẵn 1 LSX đã phát, có phân công máy (đang chạy, chưa kết thúc) và có ít nhất 1 template QC đã duyệt/đăng ký (menu QC → "Template", `/qc/templates`). Tài khoản cần quyền PRODUCTION_EDIT và QC_CREATE/QC_EDIT (ký vai trò kỹ thuật cần PRODUCTION_EDIT, vai trò QC cần QC_CREATE hoặc QC_EDIT).

**A. Mở màn hình**
1. Menu bên trái → mục QC → **"Kiểm mẫu trước chạy"** (hoặc vào thẳng `/production/samples`). Tiêu đề trang: "Phiếu QC đầu ca / giữa ca / cuối ca".

**B. Tạo đợt chạy mẫu** (bỏ qua nếu đã có đợt đang mở: vào mục C)
1. Khung **"Mở đợt chạy mẫu"**: gõ mã LSX vào ô "Mã LSX" → bấm **"Tìm LSX đã phát"** → ở dòng kết quả bấm nút chọn LSX.
2. Form hiện ra: chọn "Phân công máy hiện hành", chọn "CTĐH công đoạn", điền "Kết thúc dự kiến đợt chạy" (giờ ở tương lai), "Lý do mở / chạy lại" → bấm **"Mở đợt · Chạy mẫu mới"**.

**C. Lập phiếu mẫu**
1. Khung **"Đợt chạy và phiếu mẫu"**: ô lọc để "Đợt chạy" → bấm **"Tra cứu"** → ở dòng đợt vừa tạo bấm **"Lập phiếu mẫu"**.
2. Khung "Nhập phiếu kiểm mẫu" hiện ra: chọn "Loại QC"; bấm **"Chọn template đã đăng ký từ Drive"** rồi chọn template trong ô bên cạnh.
3. Điền "Số lượng kiểm mẫu", các dòng kết quả (Đạt/NG), Kết luận, Quyết định. Bấm **"Chọn thư mục lưu phiếu trên Drive"** và chọn thư mục.
4. Bấm **"Lưu nháp"** (hoặc "Xác nhận lưu và ký" nếu muốn ký luôn; xem bước D). Sau lưu nháp, khung **chi tiết phiếu** hiện ra bên dưới, có phần "Xác nhận kiểm tra".

**D. Ký (khung "Xác nhận kiểm tra" ở cuối phần chi tiết phiếu)**
Khung gồm: danh sách chữ ký đã có, ô **"Vai trò ký"** (Kỹ thuật / QC), ô **"Tên người ký"** (mới), vùng vẽ chữ ký, nút "Xóa nét ký" và **"Xác nhận và ký"**.

**Case 7a — template mặc định (2 vai trò Kỹ thuật + QC):**
1. Vai trò = **Kỹ thuật**, Tên người ký = **A**, vẽ nét ký, bấm "Xác nhận và ký" → danh sách hiện "A · Đã ký".
2. Vai trò = **QC**, Tên người ký = **A** (cùng tên), vẽ, bấm ký.
3. **Mong đợi:** ký được, phiếu thành "đã ký đủ" (vì template mặc định không chặn trùng tên — xem lưu ý cuối). Đây là hành vi bạn cần quyết có muốn chặn hay không.

**Case 7b — template có từ 2 vị trí ký trở lên (khai báo trong mapping template):**
Chỉ test được nếu bạn có template như vậy; nếu không có, bỏ qua.
1. Vai trò thứ nhất ký tên **A**.
2. Vai trò thứ hai ký tên **A** (hoặc " a ") → **Mong đợi:** báo lỗi 409 "Mỗi vị trí xác nhận cần người ký khác nhau", không ký được.
3. Đổi tên thành **B**, ký lại → ký được, phiếu thành "đã ký đủ".

**Case 8 — hoàn tất:**
1. Sau khi đủ 2 chữ ký (A + B hoặc A + A theo 7a): trạng thái phiếu = đã ký; xuất hiện link **"Xuất / mở phiếu QC"** → mở được PDF, có tên người ký đã nhập; file được đẩy lên thư mục Drive đã chọn (có thể chậm vài giây–phút do hàng đợi).

**Case 18 — gợi ý tên:**
1. Ở bước D, click vào ô "Tên người ký" → thấy gợi ý "A", "B" đã dùng trước đó (lưu theo trình duyệt này). Ô mặc định để trống.

**Trường hợp lỗi nên thử thêm (tại bước D):**
- Để trống "Tên người ký" → bấm "Xác nhận và ký" báo lỗi "Hãy nhập tên người ký" (hoặc nút bị khóa).
- Vẽ nét ký, nhập tên A, bấm ký lần 1 lỗi mạng/giả lập → đổi tên thành B rồi ký → phải ký mới được, không bị 422.
