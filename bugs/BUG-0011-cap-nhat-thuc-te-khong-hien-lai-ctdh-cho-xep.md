# BUG-0011 · Cập nhật theo thực tế: LSX rời kế hoạch nhưng không hiện lại ở CTĐH chờ xếp; bỏ khối Chế độ

- **Ngày phát hiện:** 2026-12-09
- **Module / màn hình:** Sản xuất / Kế hoạch (DH-01)
- **Mức độ:** trung bình
- **Trạng thái:** đã xác nhận
- **Liên quan:** BUG-0007, BUG-0009

## Triệu chứng (người dùng báo)
LSX_261129_001 có NKH_261208_01 chuyển từ tiếp tục sang kết thúc rời máy. Sau Cập nhật theo thực tế, LSX rời Gantt (đúng) nhưng không hiện ở CTĐH chờ xếp; phải bấm "Tải chế độ đã chọn" mới hiện. Người dùng muốn bỏ khối Chế độ / Tải chế độ.

## Nguyên nhân gốc
`showSyncResult` chỉ nạp bản gợi ý vào nháp, không nạp lại danh sách chờ xếp (`loadWaiting`); danh sách cũ còn loại CTĐH theo trạng thái trước khi đóng đợt.

## Cách sửa
- `frontend/production/schedule.js`: `showSyncResult` gọi `loadWaiting()` trước khi xử lý kết quả; ẩn khối `reportControls` (Chế độ, Ngày chốt, Tải chế độ đã chọn) và bỏ thông báo nhắc bấm nút đó. Các tab Kế hoạch ban đầu / Thay đổi trong ngày vẫn điều khiển `reportMode` ngầm.
- Cache tag `schedule.js?v=sync-19`.
- Dữ liệu đã đổi: không.

## Nhật ký phát hiện
- 2026-12-09: phát hiện và sửa; chờ người dùng test (tải lại cứng Cmd+Shift+R).
- 2026-12-09: tab Kế hoạch ban đầu của ngày hôm nay hiển thị bố cục so sánh (không có CTĐH chờ xếp). Sửa: tab này luôn dùng `schedule/daily/day-view?which=initial` (cùng bố cục các ngày cũ; ngày chưa có bản đầu ngày lấy bản đầu ngày gần nhất trước đó). `schedule.js`: `load`, `syncTabs`, `tabDaily.onclick`, `tabInitial.onclick`; cache `sync-20`.
- 2026-12-09: người dùng test OK (cả sửa CTĐH chờ xếp, ẩn khối Chế độ và tab Kế hoạch ban đầu) → đã xác nhận.
