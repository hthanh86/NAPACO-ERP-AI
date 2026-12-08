# BUG-0010 · Bỏ hộp xác nhận (bỏ nháp, lưu kế hoạch) và nút Tính thử/Đổi kỳ tính/Thêm lần chạy đã có

- **Ngày phát hiện:** 2026-12-08
- **Module / màn hình:** Sản xuất / Kế hoạch (DH-01)
- **Mức độ:** thấp
- **Trạng thái:** đã sửa
- **Liên quan:** —

## Triệu chứng (người dùng báo)
Người dùng yêu cầu bỏ hộp 'Bỏ bản nháp?', hộp 'Lưu kế hoạch?' (kèm tick cảnh báo), ba nút Thêm lần chạy đã có / Đổi kỳ tính / Tính thử và các dòng nhắc 'bấm Tính thử'.

## Nguyên nhân gốc
Yêu cầu thay đổi UX (không phải lỗi nghiệp vụ).

## Cách sửa
- frontend/production/schedule.js: bỏ `ask` trong `load`; `save` tự tính thử khi chưa có kết quả, tự xác nhận mọi cảnh báo (`confirmations`), lý do tự điền (`S.defaultReason` hoặc 'Điều chỉnh kế hoạch'); nút Lưu không còn khóa khi chưa tính thử; ba nút bị ẩn (code giữ nguyên); đổi các lời nhắc.
- frontend/production/schedule.html: đổi mô tả đầu trang.
- Rủi ro: cảnh báo cần xác nhận không còn hiện trước khi lưu.
- Commit: chưa commit
- Dữ liệu đã đổi: không

## Nhật ký phát hiện
- 2026-12-08: phát hiện và sửa; chờ người dùng test.
