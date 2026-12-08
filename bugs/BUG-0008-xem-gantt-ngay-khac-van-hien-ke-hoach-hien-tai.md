# BUG-0008 · Chọn ngày bắt đầu khác hôm nay, Gantt vẫn hiện kế hoạch hiện tại

- **Ngày phát hiện:** 2026-12-08
- **Module / màn hình:** Sản xuất / Kế hoạch (DH-01)
- **Mức độ:** cao
- **Trạng thái:** đã sửa
- **Liên quan:** BUG-0007

## Triệu chứng (người dùng báo)
- Chọn ngày bắt đầu quá khứ/tương lai thì Gantt vẫn hiển thị kế hoạch hiện tại (chỉ dịch khung nhìn).
- Sau các lần sửa đầu: bố cục xem lịch sử lệch (Gantt dồn vào cột hẹp), ngày không có kế hoạch báo "Không tìm thấy mã máy cần xem" và giữ lại Gantt ngày trước, ngày 07/12 có nhật ký nhưng không hiện thực tế.

## Nguyên nhân gốc
Khung ngày chỉ là cửa sổ xem, kế hoạch luôn lấy của hôm nay. Chế độ so sánh cũ dùng bố cục khác và quy tắc CSS `.workspace` (360px) ghi đè `.comparison-active`. `schedule_view.project(read_only)` không có `frozen_context` thì báo lỗi mã máy.

## Cách sửa
- backend/app/modules/production/schedule_api.py: endpoint mới `GET /api/production/schedule/daily/day-view` (chỉ đọc, bố cục như màn điều hành). Ngày không lưu kế hoạch thì lấy bản của ngày gần nhất trước đó; chưa có gì thì Gantt rỗng (ngữ cảnh rỗng). Tab Thay đổi trong ngày gắn nhật ký thực tế của đúng ngày.
- backend/app/modules/production/schedule_runs.py: `day_actual`. schedule_compare.py: ngày không lưu trả Gantt rỗng thay vì 404.
- frontend/production/schedule.js: `load`/`isOtherDay`/`S.dayTab`/`S.historical` (khóa chỉnh sửa, bỏ khôi phục nháp, bỏ loadWaiting); dòng trạng thái ngày lịch sử.
- frontend/production/schedule.css: `.schedule-page .workspace.comparison-active` (độ ưu tiên cao hơn).
- Commit: chưa commit
- Dữ liệu đã đổi: không

## Nhật ký phát hiện
- 2026-12-08: phát hiện và sửa; chờ người dùng test.
- 2026-12-08: các ngày có kế hoạch lưu trong DB: 2026-11-29, 2026-12-06, 2026-12-07. Chờ người dùng test.
