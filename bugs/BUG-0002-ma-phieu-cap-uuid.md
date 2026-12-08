# BUG-0002 · Mã phiếu cấp/trả MV_CAP / MV_TRA dùng UUID

- **Ngày phát hiện:** 2026-12-07
- **Module / màn hình:** Vật tư – Phân bổ NVL (film_movements)
- **Mức độ:** thấp
- **Trạng thái:** đã sửa (chờ người dùng test)
- **Liên quan:** BUG-0004 (cùng kiểu: id UUID thay vì mã nghiệp vụ)

## Triệu chứng
Id như `MV_CAP_1a0d4693-3a7a-4538-81f8-969b22b0d893` khó đọc; yêu cầu dạng `MV_CAP_yymmdd_xx`.

## Nguyên nhân gốc
`new_movement` ghép tiền tố với `uuid4()`.

## Cách sửa
- `allocation_service.movement_code` (mới) + `new_movement`: `MV_CAP_`/`MV_TRA_` + yymmdd + `_xx` (max trong ngày + 1, giờ Asia/Ho_Chi_Minh).
- Dữ liệu cũ: 5 phiếu dạng UUID CHƯA đổi (được tham chiếu bởi material_handovers, material_allocation_movements). Chờ quyết định của người dùng.

## Nhật ký phát hiện
- 2026-12-07: sửa phần sinh mã mới.
