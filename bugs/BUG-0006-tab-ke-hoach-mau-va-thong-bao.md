# BUG-0006 · Tab Kế hoạch ban đầu / Thay đổi trong ngày: màu tab và thông báo sai

- **Ngày phát hiện:** 2026-12-08
- **Module / màn hình:** Sản xuất / Kế hoạch (DH-01)
- **Mức độ:** thấp
- **Trạng thái:** đã sửa
- **Liên quan:** —

## Triệu chứng (người dùng báo)
- Bấm tab "Kế hoạch ban đầu" khi hôm nay chưa có kế hoạch ban đầu thì màu tab không đổi (vẫn xanh ở "Thay đổi trong ngày").
- Thứ tự tab: "Kế hoạch ban đầu" phải đứng trước "Thay đổi trong ngày".
- Chọn ngày bắt đầu quá khứ vẫn hiện vùng "Hôm nay chưa có kế hoạch ban đầu. Lưu kế hoạch hiện tại làm bản ban đầu?".

## Nguyên nhân gốc
Màu tab chỉ suy ra từ chế độ đang tải (`reportMode`); khi chưa có bản ban đầu, bấm tab không đổi chế độ nên không đổi màu. Vùng thông báo không kiểm tra ngày bắt đầu.

## Cách sửa
frontend/production/schedule.js: `tabInitial.onclick` (tô màu tab ngay khi bấm, ẩn thông báo khi ngày bắt đầu < hôm nay), `tabDaily.onclick`, thứ tự `tabBar.append`, `syncTabs`. CSS tab đã có sẵn (schedule.css).
- Commit: chưa commit
- Dữ liệu đã đổi: không

## Nhật ký phát hiện
- 2026-12-08: phát hiện và sửa; chờ người dùng test.
