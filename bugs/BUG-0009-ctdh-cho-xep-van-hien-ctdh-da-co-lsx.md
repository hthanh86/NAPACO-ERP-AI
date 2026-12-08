# BUG-0009 · CTĐH chờ xếp vẫn hiện CTĐH đã nằm trong LSX đang chạy trên Gantt

- **Ngày phát hiện:** 2026-12-08
- **Module / màn hình:** Sản xuất / Kế hoạch (DH-01)
- **Mức độ:** trung bình
- **Trạng thái:** đã sửa
- **Liên quan:** BUG-0007

## Triệu chứng (người dùng báo)
Khay tưa lưỡi tam giác, Khay núm ty, Dao bộ 2 chiếc đã có trên Gantt hôm nay nhưng vẫn hiện trong cột CTĐH chờ xếp; kéo vào kế hoạch không được.

## Nguyên nhân gốc
`readiness_service.current_or_future_planned_lines` chỉ loại CTĐH theo bản đã lưu mới nhất còn đoạn chạy sau thời điểm hiện tại. Bản v41 (07/12) hết đoạn tương lai và kế hoạch hôm nay mới là nháp chưa lưu, nên 3 CTĐH hiện như 'chưa xếp'. Frontend chỉ ẩn thẻ thuộc cấu hình mới của nháp.

## Cách sửa
- Phương án A (đã làm): frontend/production/schedule.js `renderWaiting` ẩn thẻ khi CTĐH nằm trong LSX đang hiển thị trên Gantt, available_to_schedule<=0 và không phải `continuation`.
- Phương án B (chưa làm, tạm dừng): backend `preparation` loại CTĐH có LSX đang mở (đợt chạy chưa kết thúc, không thuộc `closed_episode_runs`). Cần nếu còn hiện sai khi lọc máy/khung ngày khác.
- Commit: chưa commit
- Dữ liệu đã đổi: không

## Nhật ký phát hiện
- 2026-12-08: phát hiện và sửa; chờ người dùng test.
- 2026-12-08: người dùng reload thấy có vẻ đúng; B tạm dừng.
