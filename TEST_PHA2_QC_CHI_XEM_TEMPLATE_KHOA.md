# Case test Pha 2 — QC chỉ xem + template khóa (K9, K10, K8)

Đã build backend; frontend nạp lại bằng Cmd+Shift+R. Cần đăng nhập tài khoản đã nối Google (xem hướng dẫn nối Google) để test K10 và Drive.

## A. K9 — Tiêu chuẩn / phương pháp chỉ xem

| # | Đường đi | Kết quả mong đợi |
|---|---|---|
| A1 | Menu QC → **Phiếu QC** (`/qc`) → chọn đối tượng/lô → chọn template đã duyệt → hộp thoại nhập kết quả | Cột Tiêu chuẩn và Phương pháp là chữ chỉ đọc (không click sửa được); ô Kết quả thực tế, Đánh giá, Ghi chú vẫn nhập được |
| A2 | Menu QC → **Kiểm mẫu trước chạy** (`/production/samples`) → Đợt chạy → "Lập phiếu mẫu" → chọn template | Bảng tiêu chí: Tiêu chuẩn chỉ xem; câu hướng dẫn nói tiêu chuẩn/phương pháp lấy từ template đã duyệt |
| A3 | Lưu phiếu QC ở A1, mở PDF | Tiêu chuẩn/phương pháp trên PDF đúng như trong template |
| A4 | (Kiểm tra API) Trình duyệt F12 → Network, sửa request lưu phiếu/ký: thêm `"standard":"HACK"` vào answers rồi gửi lại (hoặc dùng "Edit and Resend") | Phiếu lưu và PDF vẫn theo template gốc, không có "HACK"; chữ ký không bị báo lệch nội dung |

## B. K10 — Template chỉ xem, sửa trên Drive thì ngừng

Điều kiện: tài khoản quản lý template (menu QC → **Template**, `/qc/templates`).

| # | Đường đi | Kết quả mong đợi |
|---|---|---|
| B1 | Mở `/qc/templates` | Đầu trang có đoạn giải thích: template chỉ xem, sửa trực tiếp trên Drive, ERP sẽ tạm ngưng, đăng ký lại bằng version mới |
| B2 | Đăng ký template mới → lưu mapping và phê duyệt | Sau khi duyệt hiện thông báo: "Đã khoá file trên Drive (chỉ xem)" **hoặc** cảnh báo vàng "Chưa khoá được file… " kèm lý do. Template vẫn Active |
| B3 | Mở file Sheet của template trên Drive (nếu B2 đã khoá) | Google báo file ở chế độ chỉ xem/bị hạn chế chỉnh sửa (có thể phải thử bằng chủ sở hữu) |
| B4 | Sửa 1 ô trong file Sheet template đã duyệt trực tiếp trên Drive (bỏ khoá nếu đang khoá). Đợi tới khi đã qua 10 phút kể từ lần kiểm trước, rồi vào Phiếu QC chọn template đó | Báo lỗi "Template đã bị sửa trên Drive, đã tạm ngưng…"; template biến khỏi danh sách; ở `/qc/templates` trạng thái = Ngưng (INACTIVE) |
| B5 | Cùng B4 nhưng ở phiếu mẫu (`/production/samples`, bước chọn template) | Cùng thông báo 409; danh sách template/bảng tiêu chí bị xóa, nhắc tải lại |
| B6 | Sau B4: tạo bản copy file trên Drive (Spreadsheet ID mới) → đăng ký version mới → duyệt | Template version mới dùng được; **phiếu cũ vẫn mở/xuất PDF đúng bản chụp cũ** |
| B7 | Ngắt mạng/Drive lỗi tạm thời rồi chọn template | KHÔNG ngưng template; chỉ không kiểm lại (có thể chọn bình thường) |
| B8 | Đăng nhập `local-admin` chưa nối Google, chọn template | Dùng bình thường (bỏ qua kiểm lại nguồn) |
| B9 | **Quan trọng:** sau khi template đã khoá (B2 báo "Đã khoá"), lập một phiếu QC/mẫu và ký đủ để xuất PDF | PDF xuất thành công lên Drive. Nếu lỗi/ treo → báo tôi ngay (rủi ro bản copy kế thừa khoá chỉ xem, đã có xử lý mở khoá nhưng chưa thử Drive thật) |

## C. K8 — Hash PDF

| # | Đường đi | Kết quả mong đợi |
|---|---|---|
| C1 | Phiếu QC đã ký và có PDF: mở chi tiết phiếu ở `/qc` | Cạnh link "Mở PDF đã xuất" có "SHA-256 PDF: 8 ký tự…", rê chuột thấy hash đầy đủ, nút "Sao chép" hoạt động |
| C2 | Phiếu mẫu đã ký đủ (`/production/samples` → Phiếu mẫu → Mở phiếu) | Cạnh "Xuất / mở phiếu QC" có hash (khi PDF đã xuất xong, không còn pending) |
| C3 | Tải PDF về, chạy `shasum -a 256 file.pdf` (Mac) | Trùng hash hiển thị (nếu PDF tải đúng file đã upload; lưu ý ghi chú bên dưới) |
| C4 | Phiếu cũ trước pha 2 | Không hiện hash (ẩn), không lỗi |
| C5 | Sửa/ký thêm khiến PDF xuất lại | Trong lúc đang xuất lại không hiện hash cũ |

## Lưu ý
- Chưa thử khoá/sao chép trên Drive thật (B2, B3, B9 là các bước kiểm chứng quan trọng nhất).
- Template đã duyệt TRƯỚC pha 2 chưa được khoá trên Drive; khoá khi duyệt/lưu mapping lại.
- Kiểm lại nguồn tối đa 1 lần/10 phút/template; sau lỗi Drive đợi 2 phút (theo từng tiến trình backend).
- Hash PDF được tính trên file backend upload; nếu Drive/Google chuyển đổi file thì hash tải về có thể khác.
- Test tự động: 77 pass / 9 fail ở 6 file liên quan; 8 fail có sẵn từ HEAD, 1 test worker flaky có sẵn. `frontend/qc/tests/mapped-dialog.cjs` có thể cần cập nhật (ô tiêu chuẩn không còn là textarea).
- Chưa dùng được Codex (MCP `codex` chưa đăng ký); các review do Claude thực hiện.
