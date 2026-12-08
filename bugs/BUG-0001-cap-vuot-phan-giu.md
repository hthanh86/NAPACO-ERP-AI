# BUG-0001 · Lập phiếu cấp vượt số kg giữ không có cách lấy thêm từ kho

- **Ngày phát hiện:** 2026-12-07
- **Module / màn hình:** Vật tư – Phân bổ NVL, "Lập phiếu cấp" (N_NVL_261129_01)
- **Mức độ:** trung bình
- **Trạng thái:** đã sửa (chờ người dùng test)
- **Liên quan:** —

## Triệu chứng
Form lập phiếu cấp không hiện số kg đang giữ; cấp quá số giữ chỉ báo lỗi cứng, không cho lấy thêm từ kho.

## Nguyên nhân gốc
Thiếu luồng nâng phần giữ khi số cấp > số giữ; form không hiển thị held_kg.

## Cách sửa
- Frontend `frontend/production/materials.js`: hiện số kg giữ ở nhãn/gợi ý; nếu kg > held thì hỏi "Số KG giữ hiện không đủ để cấp. Có muốn lấy thêm từ kho không?", OK thì gửi `top_up=true`.
- Backend `allocation_schemas.IssueInput.top_up`; `handover_service.create_issue`: nếu top_up và thiếu thì `ensure_available` rồi nâng `held_kg` (audit `MATERIAL_RESERVE_TOPUP`); kho không đủ → 409 "Trong kho thực tế không còn nữa, kiểm tra lại rồi đổi số KG cấp = số KG giữ."

## Nhật ký phát hiện
- 2026-12-07: phát hiện và sửa; backend đã build lại, chưa test.
