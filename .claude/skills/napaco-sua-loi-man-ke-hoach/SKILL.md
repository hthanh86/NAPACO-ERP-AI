---
name: napaco-sua-loi-man-ke-hoach
description: Dùng khi sửa lỗi hoặc đổi hành vi màn Kế hoạch máy NAPACO ERP (frontend/production/schedule.js, backend schedule_*). Tổng hợp bài học từ các bug phải sửa nhiều vòng (BUG-0006 đến BUG-0010) để làm đúng ngay từ lần đầu: hiểu yêu cầu, tra trạng thái dữ liệu thật, kiểm tra toàn bộ luồng, tránh lỗi cache/CSS.
---

# Sửa lỗi màn Kế hoạch (NAPACO ERP) — làm đúng từ lần đầu

Áp dụng cùng CLAUDE.md. Đọc `bugs/INDEX.md` và grep `bugs/` trước (BUG-0006..0010 đều thuộc màn này).

## 0. Phân loại lời người dùng trước khi động vào code
- **Câu hỏi** ("tại sao", "có phải", "như vậy có được không"): chỉ tra cứu và giải thích, đề xuất hướng, hỏi chọn hướng; chỉ sửa khi người dùng báo sửa (CLAUDE.md mục 8).
- **Lệnh** ("sửa", "bỏ", "thêm"): làm ngay, không hỏi lại việc nhỏ.
- Mô tả mong muốn có nhiều vế: liệt kê từng vế thành checklist và đối chiếu từng vế ở cuối. Các vòng sửa lặp thường do bỏ sót một vế (BUG-0006: quên đổi màu tab khi chưa có kế hoạch).

## 1. Đọc ảnh chụp kỹ
- Đọc dòng trạng thái, tiêu đề tab, giờ/ngày trong ảnh. Chúng cho biết người dùng đang ở **ngày nào, chế độ nào, bản nháp hay bản đã lưu** (ví dụ ngày hôm nay 09/12 khác ngày dữ liệu 07/12).
- Ảnh bị cắt hoặc lệch bố cục là manh mối (BUG-0008: Gantt dồn vào cột hẹp = lỗi CSS, không phải thiếu dữ liệu).
- Không tự suy ra "ngày hôm nay" từ dữ liệu; lấy từ ngày hệ thống/ảnh.

## 2. Tra trạng thái dữ liệu THẬT trước khi kết luận nguyên nhân
Phần lớn lỗi "sửa mãi không thấy" là do trạng thái dữ liệu khác giả định:
- Bảng `production_schedule_days`: hôm nay có thể **chưa có dòng** (nháp lấy từ `schedule_daily.source` = bản ngày trước). Mọi hàm giả định `row.update_plan_id` tồn tại đều lỗi 409 âm thầm (BUG-0007).
- Có 3 loại bản: bản đã lưu mới nhất (theo version), bản nháp chưa lưu (frontend), bản ngày lịch sử. Xác định đang bàn bản nào.
- LSX có nhiều **đợt chạy** (`production_order_assignments`): nhật ký gắn theo đợt, "Thực tế" chỉ cộng đợt hiện tại.
- Dùng đọc MySQL (docker compose exec mysql, lấy mật khẩu từ biến môi trường của container, không in ra). Tên cột thật: `ID_Lenh_SX`, `official_code`, `ID_Nhat_Ky`... không đoán.
- Trả lời "vì sao A không lên đầu" bằng dữ liệu: đợt mở? nhật ký `continue`? đã có `sync` chưa?

## 3. Kiểm tra toàn bộ đường đi của dữ liệu, không chỉ chỗ nghi ngờ
Với mỗi tính năng tự động/ẩn hiện, trả lời các câu hỏi sau trước khi báo xong:
1. Chạy khi nào? (tải trang, refresh, bấm nút, đổi tab, đổi ngày). Chuyển tab có gọi `load` không?
2. Điều kiện nào làm nó bị **bỏ qua im lặng**? (nháp đang chỉnh, nháp khôi phục từ sessionStorage, lỗi 409 bị nuốt, nút disabled).
3. Trạng thái rỗng/biên: ngày tương lai, ngày không lưu kế hoạch, chưa có kế hoạch nào, không chọn máy.
4. Hàm dùng chung có đòi tham số không có ở trường hợp này không? (BUG-0008: `project(read_only)` thiếu `frozen_context` thì báo "Không tìm thấy mã máy").
5. Lỗi tải xong có để lại giao diện cũ gây hiểu nhầm không? (Gantt ngày trước vẫn hiện sau khi lỗi.)

## 4. Ưu tiên tái sử dụng bộ hiển thị hiện có
- Muốn "xem ngày khác giống hệt hôm nay, chỉ khác dữ liệu": dựng workspace cùng cấu trúc (`schedule_view.project`) và khóa chỉnh sửa; đừng chuyển sang chế độ so sánh (bố cục khác, CSS khác). Mất 3 vòng ở BUG-0008 vì chọn sai hướng ban đầu.
- Khóa chỉnh sửa tập trung (`S.comparison`/`S.historical`) và kiểm tra các điểm: `controls()`, kéo thả (dragover/drop), khôi phục nháp, `loadWaiting`, tự đồng bộ.

## 5. Lỗi giao diện hay gặp
- **Cache**: sau mỗi lần sửa js/css, tăng `?v=` trong `schedule.html` (hiện `schedule.js?v=sync-N`, `schedule.css?v=sync-N`) và nhắc tải lại cứng (Cmd+Shift+R). Người dùng báo "không đổi" thì kiểm tra cache trước.
- **CSS độ ưu tiên**: quy tắc đặt sau cùng và selector cụ thể hơn thắng. Khi một lớp (`comparison-active`) không có tác dụng, grep tất cả quy tắc cùng thuộc tính (`.workspace{grid-template-columns}` bị trùng 3 chỗ).
- Thuộc tính `hidden` được CSS `[hidden]{display:none!important}` bảo vệ; ẩn nút bằng `hidden=true` an toàn, không xóa DOM vì mã khác còn tham chiếu `$('preview')`...
- Màu tab: chỉ dựa vào `reportMode` thì bỏ sót tab chưa có dữ liệu; đặt trạng thái tab rõ ràng.

## 6. Quy trình một vòng sửa
1. Đọc bug cũ liên quan, checklist các vế yêu cầu, trạng thái dữ liệu thật.
2. Nêu nguyên nhân bằng bằng chứng (truy vấn/dòng code), đề xuất sửa nhỏ nhất, nêu cái KHÔNG sửa được.
3. Sửa tối thiểu; backend phải build lại container (`docker-compose --env-file .mysql.env up -d --build backend`); frontend chỉ cần tăng `?v=` và tải lại.
4. `node --check frontend/production/schedule.js`, `python3 -m py_compile` file đã sửa; không tự chạy test nghiệp vụ, không đăng nhập UI khi chưa được cho tài khoản (Playwright sẽ bị chuyển trang login).
5. Báo ngắn gọn: nguyên nhân, file/hàm, cách người dùng kiểm tra (chọn ngày/tab nào), điều chưa chắc chắn. Không nói "đã kiểm tra" khi chưa chạy.
6. Cập nhật `bugs/` (bug mới hoặc ghi tiếp vào bug cũ), trạng thái `đã sửa`, chỉ `đã xác nhận` khi người dùng báo OK.

## 7. Điều cần hỏi sớm (tránh đoán sai)
Hỏi **một lần, gom lại** khi có nhiều cách hiểu về nghiệp vụ, ví dụ: tab "Thay đổi trong ngày" ở ngày cũ là *bản cập nhật đã lưu* hay *nhật ký thực tế đọc lại*; số bìa có tự trừ nhật ký không; ngày không có kế hoạch thì ẩn hay lấy ngày gần nhất. Quyết định nghiệp vụ đã chốt thì ghi vào bug để không hỏi lại.
