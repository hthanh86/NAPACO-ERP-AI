# Spec — Màn Kế hoạch: Gantt theo khung thời gian, dự kiến + thực tế

Trang: `/production/schedule`. Quy tắc chung: [CLAUDE.md](CLAUDE.md). Trạng thái: **spec đã chốt với người dùng, chưa code.** (Pha 10 trong [SPEC_VA_KE_HOACH_DOT_TIEP_THEO.md](SPEC_VA_KE_HOACH_DOT_TIEP_THEO.md) là Lô thành phẩm, nên spec này không dùng tên "Pha 10".)

## 1. Khái niệm
- **Nhật ký (NKH)** có `episode_action`: `continue` (Tiếp tục) hoặc `close` (Kết thúc đợt = rời máy). `close` đóng phân công máy (`Assignment.ended_at`), LSX vẫn chưa bị đóng.
- **Trạng thái LSX** (Chưa chạy / Đang chạy / Đã kết thúc) là thao tác "Kết thúc LSX" riêng, không đảo ngược. **Spec này không đụng tới.**
- **Lần chạy (đợt)** = một phân công máy (`Assignment`: `plan_id`, `started_at`, `ended_at`). Một LSX có thể có nhiều lần chạy; kéo LSX vào kế hoạch lại sau khi `close` sẽ tạo phân công mới, nhật ký mới thuộc đợt mới (vẫn bắt buộc đợt chạy mẫu + QC như hiện tại).
- Nhật ký `close` cũ (vd NKH02) **giữ nguyên**, không đổi về `continue`. NKH04 là nhật ký của đợt mới.

## 2. Khung thời gian xem Gantt
- Tiêu đề: **"Khung thời gian xem Gantt"**, gồm: **Ngày bắt đầu** (mặc định hôm nay) và **Số ngày** (mặc định 10, tối đa 31).
- Bỏ khỏi màn: ô khách hàng, ô tìm khách/CTĐH, nút xóa lọc.
- Bỏ ô "Ngày điều hành" khỏi màn thường. Kế hoạch lưu vào ngày lưu (hôm nay); ngày bắt đầu chạy của từng CTĐH được phép ở tương lai.
- Hiển thị mọi lần chạy có khoảng chạy **giao với khung** (kể cả Start time nằm trước khung, vẫn hiện đúng Start time).
- Chế độ "So sánh" (bản đầu ngày / bản cập nhật / thực tế) **giữ nguyên** như đã làm ở Pha 7–9; ô chọn ngày của nó chỉ hiện khi vào chế độ đó. Có thể bỏ sau nếu thấy thừa.

## 3. Hiển thị theo thời gian, không ẩn
- LSX hiện ở mọi ngày trong khung mà nó có kế hoạch hoặc có nhật ký thực tế. Ví dụ xem từ hôm qua đến 7 ngày sau: LSX_a hiện ở hôm qua (đã chạy, đã `close`) và hiện lại ở ngày mai (lần chạy tiếp) → **hai dòng, mỗi dòng một lần chạy**.
- Dòng của lần chạy đã qua: chỉ đọc. Dòng hiện tại/tương lai: sửa được (Start time chỉ từ bây giờ trở đi, theo quy tắc "không đặt giờ bắt đầu trong quá khứ").
- Nguồn dữ liệu: lần chạy đã qua = nhật ký + phân công (thực tế) + bản kế hoạch gốc theo `Assignment.plan_id` (dự kiến). Lần chạy hiện tại/tương lai = bản kế hoạch mới nhất. Lần chạy cũ không có `plan_id` (dữ liệu trước khi có phân công) chỉ hiện thực tế.
- Không có popup chi tiết hai tab; dự kiến và thực tế xem ngay trên Gantt.

## 4. Gantt: dự kiến và thực tế cùng một lane
- Mỗi dòng một lane. **Thanh dự kiến ở nửa trên, thanh thực tế ở nửa dưới** của cùng lane.
- Đoạn chưa có thực tế thì không vẽ thanh thực tế. Màu giữ theo chú giải hiện có (Thực tế · khóa, Ước tính…).

## 5. Khóa `past_plan` (sửa)
- Hiện: có nhật ký + giờ bắt đầu ở quá khứ ⇒ khóa cả dòng ([schedule_view.py:99-100](backend/app/modules/production/schedule_view.py#L99-L100), [schedule_view.py:45-46](backend/app/modules/production/schedule_view.py#L45-L46)) và nút "Cập nhật LSX đã có" mở LSX bị khóa.
- Mới:
  - Đợt đã đóng (`close`, không còn phân công mở): không khóa; lập kế hoạch chạy tiếp từ bây giờ, tạo dòng mới.
  - Đợt đang mở (nhật ký cuối `continue`): chỉ phần đã chạy khóa; phần còn lại sửa Start time / số bìa / tốc độ được từ bây giờ.

## 6. Cột chờ xếp
- CTĐH còn số lượng chưa sản xuất và chưa có lần chạy tương lai trong kế hoạch ⇒ có card ở cột chờ xếp (nút "Lập kế hoạch tiếp"). Kéo vào máy ⇒ phân công mới trên **cùng mã LSX**, bắt đầu từ bây giờ trở đi.
- LSX hết số lượng không tự biến mất: người dùng phải chọn "Kết thúc đợt" ở nhật ký.
- Cho phép chạy tiếp ở máy khác; thời gian không được trùng (CLAUDE.md mục 11).

## 7. Ngoài phạm vi
Không đổi DB schema/migration, không đổi mã chứng từ, không đổi phân quyền, không đổi trạng thái "Đã kết thúc" của LSX, không đổi cổng QC/đợt mẫu.

## 8. Đề xuất chia bước làm
1. Khung thời gian xem (bỏ bộ lọc cũ, ngày bắt đầu + số ngày, lọc theo giao khung).
2. Sửa `past_plan` + kéo tiếp LSX đã đóng đợt vào kế hoạch + card chờ xếp.
3. Dựng dòng theo từng lần chạy (nối quá khứ từ phân công/nhật ký/`plan_id`).
4. Gantt hai nửa trên/dưới (dự kiến/thực tế).

Backend sửa → phải build lại container backend; frontend chỉ nạp lại trang.
