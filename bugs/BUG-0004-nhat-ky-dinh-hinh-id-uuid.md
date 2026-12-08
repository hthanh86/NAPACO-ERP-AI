# BUG-0004 · Nhật ký định hình cũ mang id UUID thay vì NKH_yymmdd_xx

- **Ngày phát hiện:** 2026-12-07
- **Module / màn hình:** Sản xuất – Nhật ký định hình (forming_logs)
- **Mức độ:** thấp
- **Trạng thái:** đã sửa (chờ người dùng test)
- **Liên quan:** BUG-0002

## Triệu chứng
Nhật ký `c22a7caf-b312-48a7-982b-9e4845502d05` không theo quy tắc mã.

## Nguyên nhân gốc
Bản ghi lịch sử tạo trước khi có `forming_service.next_code`; các nhật ký mới đã dùng NKH_.

## Cách sửa
- Dữ liệu (DB local): đổi thành `NKH_261129_01` (theo shift_start 2026-11-29) ở `forming_logs`, `production_shift_items`, `production_shift_materials` (tắt FK checks trong transaction).
- KHÔNG sửa bản sao id cũ trong `forming_logs.shift_snapshot`, `qc_checks.FORM_DATA` (có chữ ký), `audit_log`, `legacy_requests`, `production_schedule_plans.result`. QC vẫn liên kết qua `qc_evidence_ids`.

## Nhật ký phát hiện
- 2026-12-07: đổi id xong; còn id cũ trong các bản sao lịch sử nói trên.
