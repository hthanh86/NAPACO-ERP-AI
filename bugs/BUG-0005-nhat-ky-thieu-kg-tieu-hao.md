# BUG-0005 · Lịch sử nhật ký định hình thiếu số kg tiêu hao của lần chạy

- **Ngày phát hiện:** 2026-12-07
- **Module / màn hình:** Sản xuất – Nhật ký định hình (lịch sử + chi tiết)
- **Mức độ:** thấp
- **Trạng thái:** đã sửa (chờ người dùng test)
- **Liên quan:** —

## Triệu chứng
Thẻ nhật ký/chi tiết không có số KG của lần chạy (diễn giải: tổng nhựa tiêu hao; cần người dùng xác nhận).

## Nguyên nhân gốc
Frontend không hiển thị `consumed_kg` dù API `forming/history` đã trả.

## Cách sửa
- `frontend/production/forming.js`: thêm "Tiêu hao X kg" vào thẻ lịch sử và dòng "Tiêu hao trong lần chạy" ở chi tiết.

## Nhật ký phát hiện
- 2026-12-07: sửa; chưa xác nhận "số KG" đúng ý là lượng tiêu hao.
