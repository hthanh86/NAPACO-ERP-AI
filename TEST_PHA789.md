# Test tay Đợt 1 — Pha 7, 8, 9

Thiết kế: [PHA789_THIET_KE.md](PHA789_THIET_KE.md). Backend đã build; frontend chỉ cần nạp lại cứng trang (Cmd+Shift+R) vì có cache `?v=`.

## Pha 7 — Kế hoạch (`/production/schedule`)
| # | Kịch bản | Kết quả mong đợi |
|---|---|---|
| 7.1 | Ngày chưa có bản đầu ngày: lưu kế hoạch lần đầu | Không hỏi lý do; lưu thành bản đầu ngày |
| 7.2 | Sửa kế hoạch rồi lưu lần hai trong ngày | Hộp xác nhận hiện ô "Lý do thay đổi (bắt buộc)"; để trống thì không bấm Xác nhận được |
| 7.3 | Nhập lý do, lưu | Lưu thành công; dòng trạng thái ngày hiện "Lý do bản cập nhật: …" |
| 7.4 | Gọi API save lần hai không có `change_reason` (Postman/curl) | 400 "Ngày đã có bản đầu ngày; lưu bản thay đổi cần nhập lý do…" |
| 7.5 | LSX có nhật ký **"Kết thúc"** sớm hơn kế hoạch → bấm **Cập nhật theo thực tế** | Bảng kết quả hiện `finished_early` (sớm hơn); kế hoạch dời theo thực tế; có bản cập nhật mới với lý do "Cập nhật theo thực tế" |
| 7.6 | LSX nhật ký **"Tiếp tục"**, chưa hết giờ kế hoạch → bấm nút | Dòng "giữ nguyên"; kế hoạch không đổi |
| 7.7 | Không có gì để cập nhật → bấm nút | "Không có thay đổi: kế hoạch đã khớp thực tế", không tạo bản mới |
| 7.8 | Chưa có bản đầu ngày | Nút "Cập nhật theo thực tế" bị khóa |
| 7.9 | Hồi quy: Tính thử, Chốt bản đầu ngày, so sánh với bản đầu ngày | Hoạt động như trước |

## Pha 8 — Truy xuất (`/production/trace`, menu Kế hoạch → Truy xuất)
| # | Kịch bản | Kết quả mong đợi |
|---|---|---|
| 8.1 | Tab Ngược, loại Mã LSX, nhập mã LSX đã cấp nhựa | Thẻ LSX: nhật ký, lô NVL (`N_NVL_…`, ngày SX · quy cách, NCC, IQC, kg đã cấp, link phiếu bàn giao) |
| 8.2 | Tab Ngược, loại Mã nhật ký (`NKH_…` hoặc mã cũ) | Chỉ nhật ký đó; lô lọc theo vật liệu ghi trong nhật ký nếu có |
| 8.3 | Tab Ngược, loại Mã CTĐH | Các LSX chứa CTĐH đó |
| 8.4 | Tab Xuôi, nhập mã lô `N_NVL_…` | Thông tin lô + các lần cấp → LSX → nhật ký |
| 8.5 | Mã không tồn tại | Thông báo tiếng Việt (404), không lỗi trang |
| 8.6 | Nút "Truy xuôi lô này" ở kết quả ngược | Chuyển tab Xuôi và tự tìm |
| 8.7 | Chưa bấm Tìm | Không có request nào gọi API (xem tab Network) |
| 8.8 | Thu nhỏ trình duyệt (điện thoại) | Không tràn ngang trang |

## Pha 9 — Tồn kho và menu
| # | Kịch bản | Kết quả mong đợi |
|---|---|---|
| 9.1 | Mở màn Tồn kho NVL | Có thêm 3 cột Đã giữ / Đã cấp / Khả dụng (≤2 chữ số thập phân); các cột cũ, lọc, phiếu trả chờ nhận, ký hồ sơ vẫn như trước |
| 9.2 | Đối chiếu một lô đang giữ nhựa với màn Chuẩn bị nhựa | "Đã giữ" khớp; Khả dụng = Tồn − Đã giữ (âm thì đỏ) |
| 9.3 | Bấm **Giữ** / **Cấp** (cần quyền sản xuất) | Mở `/production/materials?q=<mã lô>`, trang tự tìm theo mã lô; làm giữ/cấp bằng chức năng sẵn có |
| 9.4 | Tài khoản không có quyền sản xuất | Cột nút hiện "—" |
| 9.5 | Menu Kế hoạch | Có: Định Hình, Dữ liệu nền, Lịch làm việc, Chuẩn bị nhựa, Bàn giao NVL, Truy xuất; **không** còn "Bế Dán · Chưa triển khai" |
| 9.6 | Mở `/production/be-dan` trực tiếp | Trang vẫn mở được |

## Hồi quy nhanh (tính năng cũ)
Cấp NVL → phiếu bàn giao; ghi nhật ký hút (mã `NKH_…`); kết thúc LSX; màn danh sách LSX `/production/runs`; màn QC.

## Ghi chú
- Test tự động mới (chưa chạy): `backend/tests/test_schedule_sync_actual.py`, `backend/tests/test_trace.py`. Chạy khi bạn yêu cầu.
- Giả định cần bạn xem lại: "gộp màn đặt lịch" chỉ làm ở menu (đổi tên "Giờ làm / nghỉ mặc định" → "Lịch làm việc"); "Đã cấp" = tổng cấp − tổng trả đã xác nhận còn ở ngoài kho.
