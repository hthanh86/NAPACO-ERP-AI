# BUG-0007 · Tab Thay đổi trong ngày không tự đồng bộ thực tế; nút Cập nhật theo thực tế bị khóa

- **Ngày phát hiện:** 2026-12-08
- **Module / màn hình:** Sản xuất / Kế hoạch (DH-01)
- **Mức độ:** cao
- **Trạng thái:** đã sửa
- **Liên quan:** BUG-0008

## Triệu chứng (người dùng báo)
- LSX Dao bộ 2 chiếc (LSX_261129_001) đã chạy 07/12 (nhật ký 19:46→21:46, "tiếp tục") nhưng vẫn đứng sau Khay núm ty trong tab Thay đổi trong ngày, dù refresh.
- Nút "Cập nhật theo thực tế" bị khóa nên không bấm được.
- Mong muốn: thực tế sớm hơn thì lên trước; tab Thay đổi trong ngày luôn thấy thực tế mới nhất khi tải/refresh; Start time hiển thị giờ bắt đầu thực tế.

## Nguyên nhân gốc
Đồng bộ thực tế chỉ chạy khi bấm nút. Backend `sync` trả 409 khi hôm nay chưa có dòng `production_schedule_days` (nháp lấy từ bản ngày trước). Nút bị khóa khi chưa có bản ban đầu hoặc có nháp. Quy tắc xếp thứ tự trong `classify`/`build_suggestion` đã đúng (đợt mở + nhật ký 'continue' lên đầu).

## Cách sửa
- backend/app/modules/production/schedule_sync.py: `sync` lấy bản nguồn qua `schedule_daily.source` khi ngày chưa có dòng kế hoạch (day_version=0).
- frontend/production/schedule.js: `load` tự gọi `schedule/daily/sync-actual` rồi `showSyncResult` (bỏ qua khi có nháp khôi phục); nút `syncActual` luôn bấm được (xác nhận khi có nháp); ô Start của lần chạy đã có thực tế hiển thị giờ thực tế sớm nhất (chỉ đọc).
- Số bìa giữ giá trị đã nhập/lưu (không tự trừ số bìa nhật ký) theo quyết định của người dùng.
- Commit: chưa commit
- Dữ liệu đã đổi: không

## Nhật ký phát hiện
- 2026-12-08: phát hiện và sửa; chờ người dùng test.
- 2026-12-08: ghi nhận Dao bộ có 2 nhật ký (NKH_261129_01 đợt 1 đã đóng, NKH_261207_01 đợt hiện tại); dòng 'Thực tế' chỉ cộng nhật ký của đợt hiện tại (455 bìa), tổng LSX 565 bìa. Người dùng chọn tạm giữ nguyên logic.
