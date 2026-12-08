# Spec — Vòng đời LSX: Chờ → Đang chạy → rời máy → Đóng CTĐH → Mở lại (LSX bù)

Trang liên quan: `/production/schedule` (sắp xếp kế hoạch), màn nhật ký định hình, màn đơn hàng. Quy tắc chung: [CLAUDE.md](CLAUDE.md). Trạng thái: **spec nháp, chờ người dùng chốt các câu hỏi mở ở mục 7, chưa code.** Liên quan: [SPEC_GANTT_THEO_THOI_GIAN.md](SPEC_GANTT_THEO_THOI_GIAN.md) (mục 1, 5, 6 đã mô tả đợt/phân công; spec này làm rõ thêm trạng thái LSX và Đóng CTĐH).

## 1. Hiện trạng (đã xác minh từ code)

### 1.1 Trạng thái LSX (`production_orders`)
| Trường | Giá trị | Ai/đâu đặt |
|---|---|---|
| `status` | `Chưa chạy` (PLANNED) | `run_service.save_run` khi tạo LSX (`run_service.py:74`) |
| | `Đang chạy` (RUNNING) | `run_service.change_state(start=True)`; **tự gọi khi lưu nhật ký định hình đầu tiên** nếu LSX còn `Chưa chạy` (`forming_service.py:250`) |
| | `Đã kết thúc` (ENDED) | Thao tác thủ công "Kết thúc LSX" `change_state(start=False)` (`run_service.py:276`): bắt buộc có >= 1 nhật ký, hết phiếu bàn giao/trả NVL chờ, xử lý NVL dư; đồng thời đóng mọi phân công forming đang mở. Không đảo ngược (`save_run` từ chối sửa LSX đã kết thúc) |
| `release_state` | `draft` / `released` / `legacy` | `draft` khi tạo; `released` khi "Phát lệnh" (`release_service.release`, sinh `official_code` = `LSX_yymmdd_nnn` theo bảng `Sequence`, gọi `sync_assignments(force=True)`); `legacy` là dữ liệu cũ |
| `parent_run_id` | LSX cha | Chỉ cho phép khi cha đã `Đã kết thúc` (`run_service.py:99`). Hiện là quan hệ "lần chạy kế tiếp", chưa có `loại LSX` hay `lý do` |

### 1.2 Phân công máy (`production_order_assignments`)
- Một dòng = một đợt chạy: `run_id, stage, machine_id, order_line_id, started_at, ended_at, plan_id`. Đang trên máy khi `ended_at IS NULL`.
- Mở: `release_service.sync_assignments` khi lưu kế hoạch/phát lệnh (LSX có trong `plan.request.order`, chưa `Đã kết thúc`).
- Đóng: (a) lưu nhật ký `episode_action='close'` (`forming_service.py:285`); (b) Kết thúc LSX; (c) gỡ LSX khỏi kế hoạch/đổi máy qua `sync_assignments`.
- Mở lại đợt: sửa nhật ký `close` thành `continue` (`forming_service.save`, `reopen=True`).

### 1.3 Nhật ký định hình
- `forming_logs.shift_snapshot.forming_entry_v1.episode_action`: `continue` (mặc định) hoặc `close`. `close` đồng thời đóng "đợt mẫu" (`samples.close_episode`) và đóng phân công.
- Một LSX có nhiều đợt: đợt thứ n = phân công thứ n (`schedule_runs.log_episode`).

### 1.4 Gỡ khỏi lịch (`schedule_service`, `data.unschedule`)
- LSX `Đang chạy` chỉ gỡ được khi `releasable` = đã đóng đợt (có phân công nhưng không còn dòng mở) hoặc "idle" (mở nhưng chưa có nhật ký thực). Ngược lại báo lỗi "phải chốt/kết thúc hoặc giải phóng máy".
- Cột chờ xếp (`readiness_service`): CTĐH còn `quantity - produced` > 0 và không có lần chạy hiện tại/tương lai trong kế hoạch, LSX `Chưa chạy/Đang chạy`; đợt đã đóng không tính là lần chạy tương lai.

### 1.5 CTĐH (`order_lines`)
- Số lượng: `quantity`, `produced`, `delivered`. Còn lại = `quantity - produced`. `produced` và `production_order_items.completed_qty` tăng khi lưu nhật ký (`run_service.py:457-458`; chặn vượt `quantity` ở dòng 141 và 457).
- `order_lines.status` ∈ {`Chờ sản xuất`, `Đang làm khuôn`, `Đang sản xuất`, `Xong`, `Kết thúc`, `Hủy`} (`orders/schemas.py`). **Không có đoạn code sản xuất nào tự đặt hoặc đọc trạng thái này; chưa có khái niệm "Đóng/Mở CTĐH" trong module sản xuất.** Đây là khoảng trống cần xây.
- Một CTĐH hiện có thể thuộc nhiều LSX (`production_order_items`, khóa `(run_id, order_line_id)`); tổng `planned - completed` của các LSX `Chưa chạy/Đang chạy` khác được trừ khi tính phần còn lại (`save_run`, `other_quantities`).

### 1.6 Điểm lệch so với yêu cầu mới
1. Không có trạng thái `Chờ`; `Chưa chạy` đã phát lệnh và có phân công thì được coi là "đã xếp máy".
2. LSX thành `Đang chạy` ngay khi nhật ký đầu tiên được lưu, và **giữ nguyên** sau khi rời máy (`close`); chỉ thủ công "Kết thúc LSX" mới đổi. Không có liên kết "đủ/chạy dư thì tự đóng".
3. Không có Đóng/Mở CTĐH, không có LSX bù, không lưu lý do.

## 2. Yêu cầu do người dùng chốt

1. **Kéo vào kế hoạch chỉ là kế hoạch.** LSX ở trạng thái hiển thị **Chờ** (tab Kế hoạch trên màn nhật ký), chưa phải đang chạy.
2. **Ghi nhật ký từ tab Kế hoạch.** Người dùng chọn LSX ở tab Kế hoạch và ghi nhật ký. Khi nhật ký **mới nhất của LSX trong đợt hiện tại** là `tiếp tục` thì LSX tương đương **Đang chạy** (tab Đang chạy). LSX có nhật ký `tiếp tục` trong đợt = đang trên máy, **không được Bỏ khỏi lịch**.
3. **Nhật ký `kết thúc` = kết thúc đợt.** LSX rời máy (đóng phân công).
   - CTĐH còn thiếu: LSX/CTĐH quay lại danh sách chờ ở màn sắp xếp kế hoạch để xếp đợt tiếp theo.
   - Đã đủ hoặc chạy dư: **Đóng CTĐH**, LSX tự động đóng (`Đã kết thúc`).
4. **Mở lại CTĐH đã đóng để chạy bù** (ví dụ NG nhiều) bắt buộc **tạo LSX mới** gắn với CTĐH đó. Sau mở lại, một CTĐH có thể có 2 LSX: (a) LSX chạy đơn chính; (b) LSX chạy bù/bổ sung có **lý do bắt buộc** (lưu loại LSX chính/bù và lý do).

## 3. Mô hình trạng thái đề xuất

### 3.1 Trạng thái hiển thị của LSX (suy ra từ dữ liệu, không thêm giá trị vào `status` nếu tránh được)
| Hiển thị | Điều kiện suy ra | Tab (màn nhật ký) |
|---|---|---|
| Chờ | `released`, có phân công/kế hoạch hiện tại hoặc tương lai, **chưa có nhật ký trong đợt hiện tại** (kể cả đợt 2+ vừa xếp lại) | Kế hoạch |
| Đang chạy | Có phân công mở và nhật ký mới nhất của đợt hiện tại có `episode_action='continue'` | Đang chạy |
| Chờ xếp tiếp | Đợt đã `close`, CTĐH còn thiếu, chưa có đợt mới | Không hiện ở máy; hiện ở cột chờ xếp màn kế hoạch |
| Đã kết thúc | `status='Đã kết thúc'` | Lịch sử |

Đề xuất lưu trữ: **giữ nguyên `status`** (`Chưa chạy/Đang chạy/Đã kết thúc`) để không đụng các bộ lọc hiện có (`readiness_service`, `allocation_*`, `handover_service`, `release_service`, QC). "Chờ" và "Chờ xếp tiếp" là **trạng thái dẫn xuất** tính trong service (một hàm duy nhất), không thêm cột. Nếu muốn lưu tường minh thì là thay đổi schema, xem mục 6.

### 3.2 Chuyển trạng thái
| Từ | Sự kiện | Đến | Ghi chú |
|---|---|---|---|
| (chưa có) | Kéo vào kế hoạch + lưu | Chờ | Chỉ tạo/đổi phân công, không đổi `status` sang Đang chạy |
| Chờ | Lưu nhật ký `tiếp tục` | Đang chạy | Như hiện nay (`forming_service.py:250`), nhưng đây là bước duy nhất làm LSX "đang chạy" |
| Chờ | Gỡ khỏi lịch | Chờ xếp tiếp / quay về chờ xếp | Cho phép nếu chưa có nhật ký trong đợt |
| Đang chạy | Lưu nhật ký `tiếp tục` | Đang chạy | |
| Đang chạy | Lưu nhật ký `kết thúc` (thiếu) | Chờ xếp tiếp | Đóng phân công; CTĐH quay lại cột chờ xếp |
| Đang chạy | Lưu nhật ký `kết thúc` (đủ/dư) | Đã kết thúc | Đóng CTĐH; xem 3.3 |
| Đang chạy | Bỏ khỏi lịch | **Bị chặn** | Chỉ được sau khi nhật ký `kết thúc` đợt |
| Chờ xếp tiếp | Kéo lại vào kế hoạch | Chờ | Phân công mới, **cùng mã LSX**, đợt n+1 |
| Đã kết thúc | (không đảo ngược) | n/a | Chạy bù = LSX mới, mục 4 |

### 3.3 Đóng CTĐH khi `kết thúc` đủ/dư
- Điều kiện đủ: tại CTĐH của LSX này, `produced >= quantity` (dùng cùng ngưỡng làm tròn 2 chữ số thập phân theo CLAUDE.md mục 11; **chốt có cần dung sai không**, xem câu hỏi Q3).
- Đóng CTĐH là thao tác nghiệp vụ trong cùng giao dịch lưu nhật ký: đặt cờ đóng ở CTĐH (cần nơi lưu, xem mục 6), và nếu mọi CTĐH `enabled` của LSX đều đã đóng thì chạy luồng "Kết thúc LSX" hiện có. Luồng đó yêu cầu hết phiếu bàn giao/trả NVL chờ và xử lý NVL dư; nếu chưa thỏa thì **không tự đóng LSX**, giữ LSX rời máy và báo người dùng việc còn phải làm (Q5).
- Đóng CTĐH không được sửa `order_lines.status` ngoài quy ước nếu chưa chốt ánh xạ (Q6).

## 4. Mở lại CTĐH và LSX bù

- Thao tác "Mở lại CTĐH" (từ màn đơn hàng hoặc từ chi tiết LSX đã kết thúc) chỉ hợp lệ khi CTĐH đang đóng. Bắt buộc **lý do** (text, không rỗng) và số lượng cần bù.
- Mở lại **không sửa LSX cũ** (vẫn `Đã kết thúc`, bất biến); hệ thống tạo **LSX mới** (qua `save_run`, `parent_run_id` = LSX chính cuối cùng của CTĐH để truy vết) với `loại = bù`, `lý do`. LSX chính có `loại = chính` (mặc định cho mọi LSX hiện có).
- Mã LSX: **không đổi quy tắc** `LSX_yymmdd_nnn`, vẫn sinh ở bước Phát lệnh (cùng `Sequence`). LSX bù không có đuôi riêng; nhận biết bằng cột loại.
- Số lượng/nhu cầu:
  - `order_lines.quantity` không đổi; `produced` vẫn là sản lượng tốt tích lũy. Số bù = phần cần thêm để đạt `quantity` (ví dụ NG nhiều làm `produced` hụt) hoặc số người dùng nhập (Q2).
  - Chặn vượt ở `save_run` (`produced + other + qty - completed > quantity`) giữ nguyên, nên LSX bù chỉ lập được phần còn lại; **nếu muốn bù vượt `quantity` phải chốt riêng** (Q2).
  - Hai LSX (chính đã đóng + bù đang chờ/chạy) cùng CTĐH: phần còn lại của CTĐH chỉ tính các LSX chưa kết thúc, đúng như `other_quantities` hiện nay, nên không đếm trùng.
  - Nhu cầu NVL và "cột chờ xếp" tính theo nhựa thực tế cấp và phần còn lại (CLAUDE.md mục 11), áp dụng như LSX thường.
- NVL: LSX bù là LSX độc lập, tự cấp/bàn giao NVL (`RunMaterial`, handover); không kế thừa số dư của LSX cũ (NVL dư đã xử lý khi kết thúc LSX cũ).
- Phân quyền: **không thay đổi hệ phân quyền**; "Mở lại CTĐH" dùng quyền hiện có của lập kế hoạch sản xuất/phát lệnh (Q7 chốt cụ thể).
- Audit: ghi `ORDER_LINE_REOPEN` (ai, lúc nào, lý do, CTĐH, LSX bù tạo ra) và `ORDER_LINE_CLOSE` (kèm LSX kích hoạt), dùng `material.audit` như các sự kiện `PRODUCTION_*` hiện có.

## 5. Ca biên

| # | Tình huống | Hành vi đề xuất |
|---|---|---|
| E1 | LSX đã từng có nhật ký, đã `close`, kéo lại vào kế hoạch | Phân công mới cùng mã LSX, hiển thị **Chờ** cho đến khi có nhật ký đợt mới (khớp SPEC_GANTT mục 3, 6). Nhật ký cũ không đổi |
| E2 | LSX ghép nhiều CTĐH, nhật ký `kết thúc`, CTĐH A đủ, B thiếu | Đóng CTĐH A; LSX **không** tự `Đã kết thúc` (còn B); rời máy; quay cột chờ xếp với riêng B. Cần quyết định có tách A khỏi LSX không (Q4) |
| E3 | Mọi CTĐH ghép đều đủ/dư | Đóng tất cả CTĐH rồi tự kết thúc LSX |
| E4 | Đóng CTĐH khi còn LSX khác đang `Chưa chạy/Đang chạy` chứa cùng CTĐH | Chặn đóng, hoặc đóng và buộc các LSX kia tự rời khỏi CTĐH (Q8) |
| E5 | Mở lại CTĐH khi có LSX khác đang chờ chứa cùng CTĐH | Chặn mở lại (đã có LSX chưa kết thúc cho CTĐH); chỉ mở khi mọi LSX của CTĐH đều `Đã kết thúc` |
| E6 | Sửa nhật ký `kết thúc` thành `tiếp tục` (đang có cơ chế mở lại đợt, `reopen=True`) | Nếu đã Đóng CTĐH/LSX tự đóng thì **chặn** sửa; hoặc phải mở lại CTĐH theo mục 4 (Q9) |
| E7 | Nhật ký `tiếp tục` nhưng nhật ký sửa sau làm chạy dư/đủ | Chỉ `kết thúc` mới kích hoạt đóng, `tiếp tục` thì không bao giờ đóng |
| E8 | Kéo LSX vào kế hoạch rồi gỡ khi chưa có nhật ký | Cho phép (trạng thái Chờ), như hiện nay với `idle_open` |
| E9 | LSX `Đang chạy` bị lỗi dữ liệu (không có phân công mở, nhật ký cuối `continue`) | Coi là cần giải phóng máy thủ công; giữ cơ chế `releasable` hiện có, không tự đóng |
| E10 | Chạy dư vượt `quantity` | Không đóng ngầm: `save_shift` chặn vượt ở dòng 457; cần chốt có cho chạy dư (Q3) |

## 6. Tác động và thay đổi cần có

### 6.1 Màn `/production/schedule`
- Cột chờ xếp: thêm nguồn "chờ xếp tiếp" từ đợt đã `close` (hiện chủ yếu đã có theo SPEC_GANTT mục 6); CTĐH đã đóng không được xuất hiện.
- Nút "Bỏ khỏi lịch": ẩn/khóa theo trạng thái Đang chạy (nhật ký cuối `continue` trong đợt hiện tại); thông báo lỗi rõ thay thế thông báo hiện tại (`schedule_service.py`, `unschedule`).
- Hiển thị nhãn Chờ / Đang chạy trên thẻ LSX và Gantt.

### 6.2 Màn nhật ký định hình
- Tab **Kế hoạch**: liệt kê LSX Chờ; chọn LSX để ghi nhật ký (đã có luồng `machine_queue`/`save`, cần chỉnh điều kiện lọc để tab phản ánh trạng thái dẫn xuất).
- Tab **Đang chạy**: LSX có nhật ký `tiếp tục` trong đợt.
- Khi chọn `kết thúc` hiển thị cảnh báo: "Còn thiếu: LSX quay lại chờ xếp" hoặc "Đủ/dư: Đóng CTĐH, LSX sẽ tự đóng".

### 6.3 Màn đơn hàng
- Hiển thị trạng thái đóng/mở của CTĐH và nút "Mở lại để chạy bù" (kèm lý do) với CTĐH đã đóng; hiển thị danh sách LSX (chính/bù) của CTĐH.

### 6.4 Thay đổi schema (CẦN PHÊ DUYỆT TRƯỚC KHI LÀM, CLAUDE.md mục 5/6)
1. `production_orders`: thêm `run_kind` (`main`/`supplement`, mặc định `main`) và `supplement_reason` (text, bắt buộc khi `supplement`). Có thể thay bằng lưu trong `run_snapshot` JSON nếu muốn tránh migration, nhưng khó lọc/báo cáo.
2. Trạng thái đóng/mở CTĐH: **hiện chưa có chỗ lưu** (`order_lines.status` không được module sản xuất dùng). Phương án A: thêm cột `order_lines.production_closed_at/by` (rõ ràng, khuyến nghị). Phương án B: dùng giá trị `Xong`/`Kết thúc` của `order_lines.status` (không đổi schema nhưng phải chốt ánh xạ với màn đơn hàng, Q6). Cần chọn.
3. Không thêm giá trị mới vào `production_orders.status`; không đổi quy tắc mã LSX; không đổi khóa chính/khóa ngoại.

## 7. Câu hỏi mở cần người dùng chốt
- **Q1.** Trạng thái "Chờ": chỉ là nhãn dẫn xuất (khuyến nghị) hay lưu giá trị mới trong `status`?
- **Q2.** LSX bù: số lượng bù do hệ thống tính (phần thiếu so với `quantity`) hay người dùng nhập tự do? Có cho tổng vượt `quantity` đơn hàng không?
- **Q3.** Ngưỡng "đủ": `produced >= quantity` chính xác hay có dung sai % (ngành bao bì thường cho dư/thiếu)? "Chạy dư" có được phép lưu vượt `quantity` (hiện bị chặn ở `run_service.py:457`)?
- **Q4.** LSX ghép (E2): CTĐH đủ trước có được đóng riêng khi LSX còn tiếp tục chạy CTĐH khác, hay chỉ đóng khi cả LSX `kết thúc`?
- **Q5.** Khi tự đóng LSX mà còn NVL dư/phiếu bàn giao chưa xong: chặn lưu nhật ký `kết thúc`, hay cho lưu, để LSX rời máy rồi người dùng tự bấm "Kết thúc LSX"?
- **Q6.** Ánh xạ với `order_lines.status` (`Đang sản xuất`, `Xong`, `Kết thúc`): Đóng CTĐH = `Xong` hay `Kết thúc`? Mở lại về `Đang sản xuất`? (Hiện không có code sản xuất nào tự đổi trạng thái này.)
- **Q7.** Ai được Đóng/Mở lại CTĐH (vai trò, quyền hiện có nào)? Có cần duyệt thêm?
- **Q8.** E4: đóng CTĐH khi còn LSX khác chưa kết thúc chứa nó thì chặn hay gỡ dòng khỏi LSX đó?
- **Q9.** E6: có cho sửa nhật ký `kết thúc` đã làm đóng CTĐH/LSX không, hay khóa và chỉ cho mở lại CTĐH?
- **Q10.** Dữ liệu cũ: LSX `Đã kết thúc`/CTĐH đã đủ trước đây có coi là đã đóng (backfill) hay giữ nguyên, chỉ áp dụng từ khi triển khai?
- **Q11.** LSX bù có phải là LSX con (`parent_run_id`) của LSX chính không? (hiện ràng buộc cha phải `Đã kết thúc`, phù hợp.)

## 8. Đề xuất chia pha
1. **Pha A, trạng thái dẫn xuất và chặn Bỏ khỏi lịch** (không đổi schema): hàm trạng thái Chờ/Đang chạy/Chờ xếp tiếp dùng chung; tab Kế hoạch/Đang chạy theo nhật ký mới nhất; chặn Bỏ khỏi lịch khi đợt có nhật ký `tiếp tục`; nhãn trên màn kế hoạch.
2. **Pha B, kết thúc đợt và quay về chờ xếp**: `close` thiếu => cột chờ xếp (kiểm chứng/hoàn thiện theo SPEC_GANTT mục 6); cảnh báo trên màn nhật ký.
3. **Pha C, Đóng CTĐH và tự đóng LSX** (CẦN PHÊ DUYỆT SCHEMA, mục 6.4 điểm 2 nếu chọn phương án A): lưu trạng thái đóng, tự `Kết thúc LSX` trong cùng giao dịch khi mọi CTĐH đã đóng, audit; xử lý E2, E3, E4, E6.
4. **Pha D, Mở lại CTĐH và LSX bù** (CẦN PHÊ DUYỆT SCHEMA, mục 6.4 điểm 1): cột loại + lý do, thao tác mở lại, tạo LSX bù qua `save_run`, màn đơn hàng, audit.

Backend sửa phải build lại container backend; frontend chỉ nạp lại trang (CLAUDE.md mục 8).

## 9. Kiểm thử chấp nhận
1. Kéo LSX vào kế hoạch và lưu: LSX hiện **Chờ** ở tab Kế hoạch, `status` vẫn `Chưa chạy`, chưa vào tab Đang chạy.
2. Ghi nhật ký `tiếp tục` đầu tiên: LSX sang Đang chạy; thử Bỏ khỏi lịch => bị chặn với thông báo rõ.
3. Ghi nhật ký `kết thúc` khi CTĐH còn thiếu: phân công đóng, LSX không `Đã kết thúc`, CTĐH hiện lại ở cột chờ xếp; kéo lại => đợt mới, cùng mã LSX, hiển thị Chờ.
4. Ghi nhật ký `kết thúc` khi đủ: CTĐH đóng, LSX `Đã kết thúc`, phân công đóng, không còn trong cột chờ xếp; audit có đủ bản ghi.
5. Chạy dư (nếu Q3 cho phép): đóng đúng, số hiển thị làm tròn tối đa 2 chữ số thập phân.
6. LSX ghép A đủ B thiếu: hành vi đúng quyết định Q4, B quay chờ xếp.
7. Đóng CTĐH khi còn NVL dư/phiếu bàn giao chưa xong: hành vi đúng quyết định Q5, không mất dữ liệu.
8. Mở lại CTĐH đã đóng không nhập lý do: bị từ chối. Có lý do: tạo LSX mới `supplement`, LSX cũ vẫn `Đã kết thúc`, mã dạng `LSX_yymmdd_nnn` đúng thứ tự `Sequence`.
9. Mở lại khi CTĐH còn LSX chưa kết thúc (E5): bị chặn.
10. Phần còn lại của CTĐH sau mở lại: không đếm trùng LSX đã kết thúc; không lập LSX vượt phần còn lại (trừ khi Q2 cho phép).
11. Nhu cầu NVL, cấp/nhận của LSX bù độc lập với LSX chính; nhật ký định hình không trùng giờ trên cùng máy theo CLAUDE.md mục 11.
12. Phân quyền: người không có quyền không Đóng/Mở lại được (kiểm tra ở backend, không tin frontend).
13. Hồi quy: LSX `legacy`/`released` hiện có, màn đơn hàng, so sánh kế hoạch (`schedule_compare`), và truy vết (`trace`) hiển thị đúng với LSX bù.
