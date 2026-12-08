# BUG-0003 · Ô "Phần giữ còn lại" hiện 0E-8

- **Ngày phát hiện:** 2026-12-07
- **Module / màn hình:** Vật tư – Sửa / giải phóng NVL
- **Mức độ:** thấp
- **Trạng thái:** đã sửa (chờ người dùng test)
- **Liên quan:** quy tắc CLAUDE.md §11 (số tối đa 2 chữ số thập phân)

## Triệu chứng
Ô hiện giá trị `0E-8` thay vì `0.00`.

## Nguyên nhân gốc
Decimal(24,8) từ backend đưa thẳng vào input; step 0.00000001.

## Cách sửa
- `frontend/production/materials.js` `kgInput`: làm tròn 2 số lẻ, `step=0.01`, `min=0.01` (0 nếu cho phép 0).

## Nhật ký phát hiện
- 2026-12-07: sửa. Lưu ý: kgInput dùng chung cho các ô kg khác của form phân bổ.
