# Thiết kế Đợt 1 — Pha 7, 8, 9 (hợp đồng chung cho các agent chạy song song)

Nguồn yêu cầu: [SPEC_VA_KE_HOACH_DOT_TIEP_THEO.md](SPEC_VA_KE_HOACH_DOT_TIEP_THEO.md) (P1, P2, T1, T2, T3, T6). Quy tắc chung: [CLAUDE.md](CLAUDE.md). **Không migration, không đổi quyền, không đổi API cũ (chỉ thêm).** Agent không tự chạy test, không build Docker (Orchestrator build một lần ở cuối). Được phép kiểm tra cú pháp (`python -m py_compile`, `node --check`).

## Phân vùng file (mỗi agent chỉ sửa vùng của mình)
| Agent | Vùng sở hữu |
|---|---|
| A — backend Pha 7 | `backend/app/modules/production/schedule_*.py`, test mới `backend/tests/test_schedule_sync_actual.py` |
| B — backend Pha 8 | file MỚI `backend/app/modules/production/trace_service.py`, `trace_api.py`; đăng ký router trong `backend/app/main.py`; test mới `backend/tests/test_trace.py` |
| C — backend Pha 9 | `backend/app/modules/materials/inventory/` (dữ liệu tồn kho cho màn Tồn kho, chỉ THÊM trường) |
| D — UI Pha 9 + menu | `frontend/materials/inventory.html`, `frontend/shared/navigation.js`, `frontend/production/be-dan.html` (nếu cần) |
| E — UI Pha 7 + 8 | `frontend/production/schedule.js|html|css` (nút + lý do), file MỚI `frontend/production/trace.html`, `trace.js`, `trace.css` |

## Pha 7 — Kế hoạch (P1, P2)
Hiện đã có: bản đầu ngày (`ScheduleDay.initial_plan_id`, lưu lần đầu trong ngày), bản cập nhật (`update_plan_id`), so sánh (`/daily/compare`), `schedule_actual.py` đọc thực tế. **Còn thiếu:** (1) lý do cho bản thay đổi; (2) nút "Cập nhật theo thực tế".

1. `POST /api/production/schedule/save` thêm trường tùy chọn `change_reason: str|None` (≤500). Nếu ngày đã có bản đầu ngày (`initial_plan_id`) và lần lưu này tạo bản thay đổi (không phải lần lưu đầu của ngày) → **bắt buộc** `change_reason` không rỗng, thiếu thì 400 với thông báo tiếng Việt rõ. Lần lưu đầu ngày không cần lý do. Lưu lý do trong `SchedulePlan.request` (JSON) khóa `change_reason` và trong audit `PRODUCTION_DAY_UPDATE`. Không thêm cột.
2. `daily.metadata` thêm `update_reason` (lý do của bản cập nhật hiện tại hoặc null). Response `/view`, `/daily/compare` tự có vì dùng metadata.
3. Endpoint mới `POST /api/production/schedule/daily/sync-actual`, body `{ "day_version": int, "planning_day": date|null, "note": str|null }`, quyền = quyền lưu kế hoạch hiện có. Hành vi: chỉ chạy khi gọi; lấy bản cập nhật hiện hành của ngày; với mỗi CTĐH/LSX có nhật ký **"Kết thúc"** → cập nhật thời gian kế hoạch theo thực tế; nhật ký **"Tiếp tục"** mà chưa hết thời gian kế hoạch → giữ nguyên. Lưu thành bản thay đổi mới (lý do = `note` hoặc "Cập nhật theo thực tế"), theo đúng cơ chế lưu/lock/idempotency của `save` (dùng lại hàm hiện có, không viết logic thứ hai). Nếu không có gì đổi → không tạo bản mới, trả `changed:false`.
   Response 200: `{"changed": bool, "changes": [{"run_id","official_code","order_line_id","action":"finished_early|finished_late|kept","planned_end","actual_end"}], "day": <metadata>}`.
4. Không đổi quy tắc: kế hoạch không đặt giờ bắt đầu trong quá khứ.

## Pha 8 — Truy xuất (T2, T3)
Lô NVL = mã nhập `N_NVL_…` (`film_receipts.id`) + ngày sản xuất + quy cách; không thêm số lô NCC. Chỉ đọc dữ liệu. Quyền: người dùng đăng nhập có quyền xem sản xuất/kho (dùng dependency `access` như các router production khác; backend agent chọn đúng quyền đọc sẵn có).
- `GET /api/production/trace/backward?kind=run|diary|ctdh&code=<mã>` — kind `run`: mã LSX chính thức hoặc id; `diary`: mã nhật ký (`NKH_…` hoặc mã cũ); `ctdh`: mã CTĐH.
- `GET /api/production/trace/forward?lot=<mã nhập N_NVL_…>`
- Trang: `GET /production/trace` trả `frontend/production/trace.html` (đăng ký ở `trace_api.py`, cùng cách `schedule` trả trang).
- Lô thành phẩm (Pha 10) chưa tồn tại → không hỗ trợ `kind=lot_tp`, trả 400 "Chưa hỗ trợ".

Response backward (200):
```json
{"query":{"kind":"run","code":"..."},
 "runs":[{"run_id":"","official_code":"","status":"","machine_id":"","order_line_ids":[""],
   "diaries":[{"id":"","code":"NKH_...","date":"YYYY-MM-DD","machine_id":"","status":""}],
   "lots":[{"receipt_id":"N_NVL_...","lot_label":"<ngày SX> · <quy cách>","produced_date":"","spec":"","supplier":"","iqc":{"result":"OK|NG|null","at":null},
            "issued_kg":0,"handover_id":null,"handover_state":""}]}]}
```
Response forward (200):
```json
{"lot":{"receipt_id":"","lot_label":"","supplier":"","iqc":{"result":null},"received_kg":0,"stock_kg":0},
 "issues":[{"issue_id":"","kg":0,"handover_id":null,
   "run":{"run_id":"","official_code":"","status":""},
   "diaries":[{"id":"","code":"","date":""}]}]}
```
Trường không có dữ liệu → `null`/`[]`, không lỗi. Không tìm thấy mã → 404 tiếng Việt. Không N+1 (gom truy vấn theo danh sách id).

## Pha 9 — Tồn kho (T1) và Menu (T6)
- Backend C: dữ liệu màn Tồn kho (đường `google.script.run` tương thích → adapter trong `materials/inventory/legacy_adapter.py`/`stock.py`) mỗi dòng lô **thêm** `held_kg` (đã giữ chưa cấp), `issued_kg` (đã cấp ra sản xuất, còn tại máy hoặc đã cấp tích lũy theo cách nhất quán với màn Chuẩn bị nhựa), `available_kg` (= tồn − đã giữ), `receipt_id`. Dùng lại hàm sẵn có (`service.held_expression()`, `stock_expression()` ở `allocation_service`); không viết công thức thứ hai. Không đổi/bỏ trường cũ.
- UI D: bảng Tồn kho thêm 3 cột "Đã giữ", "Đã cấp", "Khả dụng" (số làm tròn ≤2 chữ số, dùng `number-round.js`); cột thao tác thêm nút **Giữ / Cấp** chuyển sang chức năng sẵn có: `/production/materials` (kèm tham số tìm theo mã lô nếu màn đó hỗ trợ; nếu không, mở trang với `q` hợp lý). **Không viết logic giữ/cấp thứ hai.** Chỉ hiện nút khi người dùng có quyền tương ứng như menu hiện tại.
- Menu D: (a) thêm `/production/handovers` vào nhóm "Kế hoạch" hoặc nhóm phù hợp, hiện cho người có quyền như dòng 100 hiện tại; (b) thêm mục "Truy xuất" → `/production/trace`; (c) "gộp màn đặt lịch": gộp "Giờ làm / nghỉ mặc định" và lịch máy trong "Dữ liệu nền" thành **một** mục menu "Lịch làm việc" trỏ `/production/calendar-settings` (trang đó đã có link sang lịch riêng theo máy); không xóa trang nào; (d) ẩn mục "Bế Dán · Chưa triển khai" khỏi menu (giữ nguyên file `be-dan.html`). Nhớ tăng chuỗi `?v=` cache của navigation.js ở các trang đang nhúng nếu đổi (chỉ khi cần).

## Pha 7/8 UI (E)
- Màn `/production/schedule`: nút **"Cập nhật theo thực tế"** (confirm → gọi endpoint sync-actual → hiển thị danh sách `changes`, tải lại workspace; `changed:false` → thông báo "Không có thay đổi"). Ô nhập **"Lý do thay đổi"** khi lưu bản thay đổi (chỉ yêu cầu khi `day.initial_plan_id` đã có và không phải lần lưu đầu ngày); gửi `change_reason`. Hiển thị `update_reason` cạnh thông tin bản cập nhật.
- Trang `/production/trace`: hai tab "Ngược (LSX/nhật ký/CTĐH → lô NVL)" và "Xuôi (lô NVL → LSX/nhật ký)"; ô nhập + nút Tìm (chỉ gọi API khi bấm, theo CLAUDE.md §4.1); kết quả dạng thẻ/bảng, link sang `/production/handovers?document_id=…` và `/production/runs`. Responsive, tiếng Việt, cùng phong cách các trang production (`users.css`, `planning.css`, `navigation.js`).
