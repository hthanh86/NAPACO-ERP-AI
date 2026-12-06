# Test tay Pha 4 + 5 + 6

Thiết kế/API thực tế: [PHA456_THIET_KE.md](PHA456_THIET_KE.md). Đã sao lưu DB trước khi áp dụng migration **019** (`backups/napaco-20261204-164425.sql.gz`); backend đã build lại. Nạp lại trang bằng Cmd+Shift+R.

**Chuẩn bị chung**
- Tài khoản dùng chung; khi ký, gõ **tên cá nhân** (A, B).
- Pha 5 — Drive: cần tài khoản đã nối Google và system_settings `HANDOVER_ROOT_FOLDER_ID` (id thư mục Drive gốc cho hồ sơ giao nhận, INSERT thủ công như `QC_ROOT_FOLDER_ID`). **Chưa thử Drive thật**, chỉ mock. Chưa cấu hình thì hồ sơ báo "Drive lỗi" nhưng nghiệp vụ vẫn lưu (đó cũng là kịch bản test).
- Mã quyền mới: `MATERIAL_HANDOVER_ISSUE`, `FILM_RECEIVE_SIGN` (ADMIN, QLSX, KHO, QC), `MACHINE_RECEIVE_SIGN` (KTV). Quyền cũ (`PRODUCTION_EDIT`…) vẫn dùng được; muốn siết chỉ dùng mã mới: thêm `system_settings` `HANDOVER_STRICT_SIGN_PERMISSIONS=1`. **Cần bạn duyệt ma trận này.**

## Pha 4 — Kết thúc LSX còn nhựa dư (màn Lần chạy `/production/runs`)
| # | Kịch bản | Kết quả mong đợi |
|---|---|---|
| 4.1 | LSX đang chạy, đã có nhật ký, còn ~20 kg nhựa dư → bấm "Kết thúc lần chạy" | Hộp thoại liệt kê từng lô còn dư (kg) với 3 lựa chọn: Chưa xử lý / Trả kho / Chuyển sang LSX khác |
| 4.2 | Chọn "Trả kho" 20 kg → xác nhận | LSX kết thúc; có phiếu trả **chờ kho** (ở Tồn kho NVL, mục phiếu trả chờ xác nhận) |
| 4.3 | Chọn "Chuyển sang LSX khác": chọn LSX đích + CTĐH, kg chuyển, kg đo thực tế (≥ kg chuyển) | LSX kết thúc; phiếu chuyển nháp xuất hiện ở LSX đích tại `/production/handovers`, ký cấp/nhận hoàn tất được |
| 4.4 | Để "Chưa xử lý" cho một lô → xác nhận | Hỏi xác nhận; LSX vẫn kết thúc (không còn bị chặn vì dư) |
| 4.5 | Nhập kg trả > số dư lô | Báo lỗi tiếng Việt, LSX **không** kết thúc |
| 4.6 | Chọn "Chuyển" bằng tài khoản không có quyền NVL_RECEIVE/NVL_STOCK_VIEW | Lỗi 403 có hướng dẫn quyền; LSX không kết thúc, không phiếu nào tạo |
| 4.7 | LSX còn **phiếu bàn giao nháp/chờ nhận** hoặc **phiếu trả chờ kho từ trước** → Kết thúc | Vẫn bị chặn (toàn vẹn dữ liệu) |
| 4.8 | LSX chưa có nhật ký nào → Kết thúc | Báo "Cần có ít nhất một nhật ký sản xuất trước khi kết thúc LSX." |
| 4.9 | Kết thúc LSX còn dư **từ trang Kế hoạch/Lịch** (`/production/schedule`) | Vẫn bị chặn như cũ (trang đó chưa có hộp thoại xử lý nhựa dư) |
| 4.10 | LSX không còn nhựa dư → Kết thúc | Hộp thoại không có lô; kết thúc bình thường |

## Pha 5 — Giao nhận có ký + hồ sơ Drive
| # | Kịch bản | Kết quả mong đợi |
|---|---|---|
| 5.1 | Nhận màng từ NCC (`/materials/receiving`): lưu nhập kho | Sau lưu, hộp thoại ký hiện lần lượt cho từng mã N_NVL (người giao + người nhận, nét ký, kg thực nhận tùy chọn, ảnh tùy chọn) |
| 5.2 | Ký người giao "A", người nhận cũng "A" | Bị chặn: người nhận trùng người giao |
| 5.3 | Giao "A", nhận "B", đủ hai chữ ký | Có PDF; trạng thái Drive ok + link (nếu Drive cấu hình), hoặc "Drive lỗi" + nút Thử lại (nếu chưa), tồn kho không đổi |
| 5.4 | Đóng hộp thoại không ký | Nhập kho vẫn lưu; mã N_NVL đó mang cờ "Thiếu bằng chứng" |
| 5.5 | Cấp kho → máy với lô **NG** hoặc **chưa IQC** (`/production/handovers`) | Hiện cảnh báo IQC + ô xác nhận; chưa tích thì không ký cấp được; tích rồi cấp được, phiếu/PDF ghi người xác nhận |
| 5.6 | Cấp lô IQC OK | Không có cảnh báo, ký bình thường |
| 5.7 | Phiếu chờ nhận: nhập kg thực nhận, đính ảnh cân/nhãn (JPEG/PNG ≤4MB), ký nhận khác tên người cấp | Lưu được; không nhập ảnh/kg vẫn lưu nhưng có cờ thiếu bằng chứng |
| 5.8 | Phiếu đã nhận: "Thử lại Drive" | PDF đẩy lại, không tạo file trùng trên Drive |
| 5.9 | Trả nhựa dư (Tồn kho NVL → phiếu trả chờ → "Ký hồ sơ trả"): người trả + người nhận kho khác tên | Ký được, PDF lên Drive; nút "Đã nhận đủ" cũ vẫn chạy |
| 5.10 | Chuyển nhựa giữa LSX: ký cấp/nhận | Như phiếu cấp; PDF lên Drive; lô chưa IQC-OK không còn lỗi AttributeError |
| 5.11 | Tài khoản chỉ có quyền đọc (không có quyền ký) thử ký/đính ảnh/thử lại Drive | Bị từ chối 403 |
| 5.12 | Ký tên có dấu dạng khác nhau (gõ "Nguyễn A" rồi dán "Nguyễn A" từ nguồn khác) cho hai bên | Vẫn bị coi là cùng người |

## Pha 6 — Cần bổ sung (`/production/pending`, menu QC → "Cần bổ sung")
| # | Kịch bản | Kết quả mong đợi |
|---|---|---|
| 6.1 | Mở trang | Chưa tải dữ liệu cho tới khi bấm "Tìm" |
| 6.2 | Ca máy có phân công (ngày đã qua) nhưng không có nhật ký → Tìm | Dòng "Ca chạy thiếu nhật ký" (NO_JOURNAL) |
| 6.3 | Nhật ký định hình không gắn phiếu mẫu QC | Dòng "Định hình thiếu mẫu QC"; sau khi gắn phiếu hợp lệ → hết xuất hiện |
| 6.4 | Phiếu bàn giao đã ký nhưng chưa có ảnh / (đã nhận) chưa có kg thực nhận | Hai dòng thiếu ảnh / thiếu kg; bổ sung (5.7) rồi Tìm lại → hết |
| 6.5 | Phiếu nhận màng chưa ký / thiếu ảnh | Dòng "Nhận màng thiếu ảnh" |
| 6.6 | Lọc theo loại, theo từ–đến ngày, phân trang; không chọn ngày | Mặc định 90 ngày gần nhất; từ > đến bị báo lỗi |
| 6.7 | Bấm "Mở" ở một dòng | Mở màn liên quan (link nhật ký/nhận màng có thể chưa tự chọn đúng bản ghi — xem ghi chú dưới) |

## Hồi quy cần xem lại nhanh
- Pha 3: ghi/sửa nhật ký, mã NKH, đóng đợt/tiếp tục (xem TEST_PHA3_NHAT_KY.md).
- Pha 1–2: ký bàn giao NVL cũ (người cấp ≠ người nhận), phiếu QC chỉ xem tiêu chuẩn.
- Cấp NVL cho LSX và phiếu trả/chuyển cũ vẫn chạy.

## Ghi chú / điểm đã biết
- Test tự động: 71/72 pass khi chạy ở container (1 test pha 3 fail do DB thật đã có nhật ký `NKH_261204_01` hôm nay — lỗi cô lập test, không phải lỗi logic).
- Chưa thử Drive thật; chưa làm cấu hình chọn thư mục Drive trên UI (hồ sơ vào thư mục gốc `HANDOVER_ROOT_FOLDER_ID`).
- Hộp thoại kết thúc nhựa dư chỉ có ở màn Lần chạy; trang Lịch giữ chặn cũ.
- Link trong "Cần bổ sung" tới `/production/forming?run_id=&log_id=` và `/production/receiving?…` có thể chưa tự chọn bản ghi.
- Token xác nhận **sửa** phiếu không gắn nội dung sửa (có từ trước pha 5) — chưa đổi.
- Downgrade migration 019 xóa cả dòng quyền mới do admin chỉnh tay — chỉ ảnh hưởng nếu hạ cấp.
- Dữ liệu cũ (nhận màng/bàn giao trước pha 5) sẽ hiện "thiếu bằng chứng" trong Cần bổ sung; dùng lọc ngày.
- Chênh lệch kg giao – kg thực nhận (hiện chỉ chặn nhận > giao) sẽ được xử lý ở Pha 5b; xem `SPEC_VA_KE_HOACH_DOT_TIEP_THEO.md` mục "Pha 5b".
