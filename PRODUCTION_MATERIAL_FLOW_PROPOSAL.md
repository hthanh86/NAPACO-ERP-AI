# Đề xuất đơn giản hóa luồng: Kế hoạch → Cấp nhựa → Nhật ký + QC

Ngày 27/11/2026. **Trạng thái: đã chốt yêu cầu với người dùng, CHƯA CODE.** Không migration/thay schema nếu chưa được duyệt riêng. Quy tắc làm việc theo `CLAUDE.md`.

## 1. Mục tiêu

Nhân viên thao tác ít nhất có thể: không nhập lại cùng số kg nhựa nhiều lần, không phải nhớ thứ tự giữa 5–6 màn hình. Vẫn giữ truy vết QMS (ký cấp, ký nhận, đối soát theo lô).

## 2. Luồng hiện tại (đã đọc code)

1. **Kế hoạch ĐH-01**: Dữ liệu nền (định mức) → Chuẩn bị nhựa (`Giữ ngay`, nhập kg) → Kế hoạch (chọn CTĐH, định mức, nguồn đã giữ → Tính thử → Lưu) → Lần chạy (`Phát LSX`) → phân công máy.
2. **Cấp nhựa**: Chuẩn bị nhựa → `Lập phiếu cấp từ phần giữ` (chọn LSX, nhập kg lần nữa) → phiếu bàn giao → kho `Ký cấp` → người nhận `Ký nhận`.
3. **Nhật ký + QC**: mở đợt chạy mẫu → QC mẫu đầu/giữa/cuối ca (kỹ thuật + QC ký) → Nhật ký hút (máy, LSX, bìa tốt/NG, giờ, NVL theo lô) → trả nhựa dư → kết thúc.

## 3. Vấn đề đã xác định

1. `reserve()` trong `backend/app/modules/materials/inventory/allocation_service.py` cần định mức; `frontend/production/materials.js` gửi `standard_id: null` nên `reservation_standard()` tự đoán (định mức của LSX đang có, hoặc định mức active đầu tiên theo mã). Sản phẩm chưa có định mức → lỗi "lập kế hoạch cho sản phẩm trước".
2. Cùng số kg đi qua 4 trạng thái, mỗi trạng thái nhập một lần: giữ (`Allocation.held_kg`) → bố trí lần chạy (`RunMaterial.planned_kg`) → phiếu nháp (`reserved()` trong `handover_service.py`) → đã cấp/ký nhận. Mỗi bước có lỗi 409 riêng.
3. Thứ tự ngược: phải giữ nhựa theo CTĐH trước kế hoạch, nhưng chỉ lập phiếu cấp sau khi LSX đã phát.
4. Nhiều màn hình, không có chỉ dẫn bước kế tiếp.
5. Nhật ký (`frontend/production/forming.html/js`): bảng NVL 7 cột + 2 tab; số dư theo lô khác 0 thì không kết thúc được lệnh.
6. Trả nhựa dư 2 bước thủ công (lập trả / "Đồng bộ trả từ nhật ký", rồi kho xác nhận).

## 4. Quyết định đã xác nhận với người dùng

1. Gộp **giữ + bố trí nhựa** ngay tại màn kế hoạch (theo từng CTĐH / lần chạy): ĐỒNG Ý. Vẫn **giữ cách giữ sớm** (khi chưa có kế hoạch) ở "Chuẩn bị nhựa".
2. **Phiếu cấp**: để nháp đơn giản. Về sau sẽ làm template GSheet và người dùng chọn phiếu theo template (giống mục QC: `QC_TEMPLATES`, mapping Drive). KHÔNG đầu tư tự sinh phiếu phức tạp bây giờ.
3. **Chữ ký**: giữ CẢ ký cấp và ký nhận.
4. **Định mức**: 1 sản phẩm có 1 định mức chuẩn; mỗi lần chạy được phép chỉnh thông số khác chuẩn (dùng nhựa tồn khác chuẩn, người chạy khác điều chỉnh khác).
5. **Nhật ký**: do công nhân nhập, hoặc văn phòng nhập thay. Các ô **tốc độ, kéo màng, khối lượng bìa là bắt buộc nhập**.

## 5. Thiết kế đề xuất

- **A. "Giữ & bố trí" một bước tại màn kế hoạch** (`frontend/production/schedule.js`, backend `schedule_service.py`): trong editor lần chạy, bảng chọn lô nhựa chỉ hiện tồn kho đúng vật liệu của định mức đã chọn, kg gợi ý = nhu cầu (kg cơ bản + hao hụt). Chọn lô + kg → backend tạo phần giữ và bố trí cho lần chạy trong CÙNG transaction với lưu kế hoạch (tái dùng `reserve()`, `ensure_available()` — docstring của hàm này đã dự kiến dùng cho plan-save). `standard_id` lấy từ lần chạy, không đoán.
- **B. Phiếu cấp nhanh**: nút trên lần chạy lập phiếu nháp từ phần đã bố trí (điền sẵn LSX + kg còn lại). Giữ `Ký cấp` + `Ký nhận` như hiện tại. Template GSheet làm ở giai đoạn sau.
- **C. Thông số theo lần chạy**: định mức chuẩn làm giá trị điền sẵn; sửa riêng cho từng lần chạy được lưu trên lần chạy, không ghi đè định mức chuẩn.
- **D. Nhật ký gọn**: lô đã ký nhận tự điền; mặc định 1 ô "KG cuối kỳ" mỗi lô, các cột đầu kỳ/nhận thêm/trả-chuyển chỉ đọc; giữ ô tốc độ/kéo màng/khối lượng bìa (bắt buộc); nút "Trả nhựa dư & kết thúc" tạo phiếu trả luôn; ghi rõ người nhập thay khi văn phòng nhập.
- **E. Thanh trạng thái lần chạy**: Kế hoạch ✔ → Phát LSX ✔ → Nhựa đã chọn ✔ → Ký cấp/nhận ⏳ → Mẫu QC ⏳ → Nhật ký.
- **F. Cảnh báo sớm** khi sản phẩm chưa có định mức: hiện ngay trong màn chọn nhựa kèm đường dẫn tới Dữ liệu nền.

Thứ tự làm: A → B → D → E → F → C (C cần xác minh nhiều nhất).

## 6. Cần xác minh trước khi code

1. `schedule.js` (`differsFromRecipe`, `persistEditorStandard`): sửa thông số trong lần chạy hiện có tạo phiên bản định mức mới không? Mục 4.4 yêu cầu chỉnh theo lần chạy mà không đổi định mức chuẩn.
2. `run_service.bind_material` chỉ cho `release_state=='draft'`; sau phát hành bố trí đi qua `handover_service.bind_issue_source`. Xác định điểm gộp để cả hai trạng thái đều đúng.
3. Mâu thuẫn quy tắc: tài liệu `FlowSanXuat.md` nói tốc độ/trọng lượng chưa đo thì để trống, không suy từ kế hoạch; nay yêu cầu bắt buộc nhập. Cần chốt: điền sẵn từ định mức/lần chạy để công nhân xác nhận/sửa, hay để trống bắt nhập tay. Kiểm tra dữ liệu lịch sử thiếu các ô này không bị chặn khi sửa.
4. Quyền "văn phòng nhập thay công nhân": kiểm tra mô hình quyền hiện có, không đổi phân quyền nếu chưa duyệt.
5. Giữ `Idempotency-Key`, `version`, khóa `lock_state` như các API ghi hiện có; thêm endpoint mới, không đổi API contract cũ.

## 7. Ràng buộc khi thực hiện

- Chỉ đọc/sửa file cần thiết; không refactor ngoài phạm vi; không migration khi chưa duyệt.
- Trước khi test hỏi lại có cần test không; build cho người dùng tự test; không deploy.
- Dữ liệu LSX cũ (chưa phát hành) giữ nguyên, không tự chuyển đổi.
