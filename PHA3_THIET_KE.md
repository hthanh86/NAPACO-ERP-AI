# Pha 3 — Nhật ký hút: hợp đồng thiết kế (backend ⇄ frontend)

Nguồn: [SPEC_VA_KE_HOACH_DOT_TIEP_THEO.md](SPEC_VA_KE_HOACH_DOT_TIEP_THEO.md) mục A2 (N1–N5, N7) và pha 3 ở mục C. File này là **hợp đồng chung** để backend và frontend làm song song. Không đổi tên bảng/cột, **không migration** (dòng setup/nghỉ lưu trong JSON `shift_snapshot` hiện có).

## 1. Mã nhật ký `NKH_yymmdd_xx` (N1)
- Backend tự sinh khi **tạo mới** qua `POST /api/production/forming/runs/{run_id}/logs`: `NKH_` + ngày (`yymmdd`, ngày theo `shift_start` / `run_date`, giờ VN) + `_` + `xx` (01–99). `xx` = số lớn nhất đã dùng trong ngày + 1, tính trong cùng giao dịch/khóa của `allocation_api.write` (không trùng khi ghi đồng thời).
- Quá 99 nhật ký trong một ngày → lỗi 409 rõ ràng tiếng Việt.
- `id` do client gửi trong body **bị bỏ qua khi tạo mới** (vẫn nhận field để giữ contract). Giá trị client gửi là **ID tạm** (`provisional id`) dùng để gắn phiếu mẫu/QC đã lập trước khi lưu nhật ký (hiện phiếu lưu `journal_id` = ID tạm). Backend phải giữ nguyên liên kết này: lưu ID tạm vào `shift_snapshot.forming_entry_v1.provisional_id` và mở rộng các truy vấn liên kết (`implicit` trong `forming_service.save`, `samples.forming_evidence_link`, `samples.linked_logs`) để nhận cả ID tạm. **Không sửa nội dung phiếu QC đã ký.**
- Response của POST (và mọi nơi trả `id`) trả `id` = mã `NKH_…`. Frontend phải dùng `id` trả về, không dùng ID tạm.
- Mã cũ (uuid) giữ nguyên; sửa nhật ký (`PUT …/logs/{log_id}`) không đổi mã.

## 2. Dòng thời gian trong ca (N3)
Thêm vào `FormingInput` (và chỉ nhận ở đây):
```json
"time_intervals": [
  {"kind": "setup|lunch|break", "start": "2026-12-03T10:00:00+07:00", "end": "2026-12-03T10:30:00+07:00"}
]
```
- `kind`: `setup` (setup/lên khuôn), `lunch` (nghỉ trưa), `break` (nghỉ khác). Tối đa 20 dòng; mặc định `[]` (máy chạy thông trưa = không có dòng nghỉ).
- Backend kiểm: có múi giờ, `end>start`, mỗi dòng **nằm trong [start, end] của nhật ký**, các dòng **không chồng nhau**. Sai → 422/400 với thông báo tiếng Việt.
- Backend tính (làm tròn giây): `setup_seconds = Σ setup`, `break_seconds = Σ lunch+break`, `pure_seconds = (end−start) − setup_seconds − break_seconds`. **Chạy thuần = (kết thúc − bắt đầu) − tổng các dòng.** Ghi đè `pure_seconds`/`setup_seconds` client gửi (client không còn gửi hai trường này cho định hình).
- Lưu trong `shift_snapshot.forming_entry_v1.time_breakdown = {"intervals":[…], "setup_seconds","break_seconds","pure_seconds","elapsed_seconds"}` và vẫn ghi `shift_snapshot.pure_seconds`, `shift_snapshot.setup_seconds` (history_service đang đọc hai khóa này).
- Ví dụ: ca 07:00–16:00 + một dòng `lunch` 12:00–13:00 → `pure_seconds` = 8h = 28800.
- Context `GET …/context` (khi sửa, `journal.snapshot.forming_entry_v1.time_breakdown`) trả lại để frontend nạp. `time_calculation` cũ (`timing_calculation`) giữ nguyên.

## 3. Làm tròn và gram (N4)
- `seconds_per_cycle`, `pull_mm`: làm tròn tối đa 2 chữ số thập phân (backend `round_2`, frontend `number-round.js`).
- Trọng lượng bìa: **giao diện và nhập/hiển thị bằng gram** (làm tròn 2 chữ số). API giữ tên trường `sheet_weight_kg` (không đổi contract) = gram/1000; backend làm tròn theo gram (`round_2(kg*1000)/1000`) trước khi lưu `log.sheet_weight` (gram, như hiện tại).
- Mọi số hiển thị/nhập/lưu khác của màn nhật ký (kg NVL, số phút, giờ) tối đa 2 chữ số thập phân.

## 4. Danh sách nhật ký theo LSX (N2)
- API sẵn có: `GET /api/production/forming/history?run_id=…&page&size` và `GET …/runs/{run_id}/summary`. Bổ sung vào mỗi item của `history` (chỉ **thêm** trường, không đổi trường cũ): `pure_seconds`, `setup_seconds`, `break_seconds` (null nếu nhật ký cũ không có), `episode_action` (`continue|close|null`).
- Frontend (màn `forming.html`): sau khi chọn LSX hiện **danh sách nhật ký của LSX** (mã `NKH_…`, giờ, tốt/NG, chạy thuần); bấm một dòng → mở chi tiết (hộp `journal`), có nút **Sửa** (khi còn đủ điều kiện).

## 5. Sửa nhật ký đã chọn "Kết thúc đợt" (N5)
Hoàn thiện theo phần đã có (`closed_log_assignment`, `reopen` trong `forming_service`): sửa nhật ký cuối đã `episode_action='close'` thành `continue` phải **mở lại đợt + phân công** trong cùng giao dịch; bị chặn nếu máy đang chạy LSX khác (`continue_blocked`), đợt đã hết hạn/đổi kế hoạch, hoặc LSX đã kết thúc. Giữ `close` → `close` vẫn hoạt động. Frontend: ô "Sau nhật ký này" khi sửa phải cho đổi lại "Tiếp tục" (vô hiệu hóa kèm lý do nếu `continue_blocked`). Bắt buộc có test (backend) cho: close→continue OK, close→continue khi máy bận LSX khác bị chặn, close→close, mở lại rồi tạo nhật ký tiếp theo.

## 6. Câu báo lỗi kết thúc LSX (N7)
`run_service.change_state` (kết thúc): điều kiện giữ nguyên (cần ≥1 bản ghi nhật ký), **chỉ đổi lời**:
- `Cần chốt ít nhất một ca trước khi kết thúc.` → `Cần có ít nhất một nhật ký sản xuất trước khi kết thúc LSX.`
- `Còn cấp/trả chưa chốt vào ca; chốt ca trước khi kết thúc.` → `Còn cấp/trả NVL chưa được ghi vào nhật ký; hãy ghi nhật ký trước khi kết thúc LSX.`
- Cập nhật các test/FE đang so khớp chuỗi cũ.

## 7. Giữ nguyên (không được làm hỏng)
Quy tắc N8 / CLAUDE.md §11: không đặt giờ trong quá khứ cho kế hoạch, nhật ký đúng máy và không trùng giờ, nhu cầu theo nhựa thực tế cấp; idempotency key, `source_hash`, bằng chứng QC tùy chọn, `Idempotency-Key`, cân đối NVL theo nguồn.

## 8. Phân việc
| Agent | Phạm vi file | Không được đụng |
|---|---|---|
| backend-logic | `backend/app/modules/production/forming_*.py`, `run_service.py` (chỉ câu báo lỗi), `sample_service.py` (liên kết ID tạm), `backend/tests/test_forming_diary.py` (+ test cập nhật chuỗi cũ) | `frontend/` |
| ui-frontend | `frontend/production/forming.html`, `forming.js` (+ CSS cục bộ trong file) | `backend/` |
| qa-reviewer | chỉ đọc, sau khi hai agent xong | — |
