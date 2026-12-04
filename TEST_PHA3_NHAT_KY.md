# Test tay Pha 3 — Nhật ký hút

Thiết kế: [PHA3_THIET_KE.md](PHA3_THIET_KE.md). Màn hình: `/production/forming`. Backend đã build lại, nạp lại trang bằng Cmd+Shift+R.
Điều kiện chung: có máy định hình, một LSX đã phát và đang gán cho máy, đã cấp nhựa cho LSX.

| # | Kịch bản | Kết quả mong đợi |
|---|---|---|
| 1 | Ghi nhật ký hút đầu tiên trong ngày (nhập tốc độ, kéo màng, gram bìa, số bìa, kg NVL) rồi lưu | Thông báo lưu hiện mã `NKH_yymmdd_01` (yymmdd = ngày bắt đầu nhật ký) |
| 2 | Ghi nhật ký thứ hai cùng ngày (giờ sau nhật ký 1) | Mã `NKH_yymmdd_02` |
| 3 | Ca 07:00–16:00, thêm một dòng **Nghỉ trưa** 12:00–13:00 | Ô Chạy thuần hiện 08:00; lưu xong mở chi tiết thấy chạy thuần 8h, nghỉ 1h |
| 4 | Ca 07:00–16:00, không thêm dòng nào (chạy thông trưa) | Chạy thuần 09:00 |
| 5 | Thêm dòng Setup 07:00–07:30 và Nghỉ khác 10:00–10:15 | Chạy thuần = ca − 30′ − 15′; chi tiết hiện đủ setup/nghỉ |
| 6 | Dòng thời gian nằm ngoài khoảng bắt đầu–kết thúc; hai dòng chồng nhau; "đến" ≤ "từ" | Giao diện báo lỗi dưới bảng và chặn lưu |
| 7 | Nhập tốc độ 1.2345, kéo màng 10.999, gram bìa 12.3456 | Hiển thị/lưu 1.23, 11, 12.35 (tối đa 2 chữ số thập phân) |
| 8 | Chọn LSX → bấm "Xem nhật ký" | Thấy danh sách nhật ký của LSX (mã NKH, giờ, tốt/NG, chạy thuần/setup/nghỉ); bấm dòng mở chi tiết, có nút Sửa |
| 9 | Ghi nhật ký, chọn "Kết thúc đợt", lưu. Mở lại nhật ký đó, sửa → chọn "Tiếp tục", điền lý do | Lưu được; đợt và phân công máy mở lại |
| 10 | Như 9 nhưng trong lúc đó máy đã chạy LSX khác | "Tiếp tục" bị vô hiệu kèm lý do màu đỏ; vẫn lưu được ở chế độ "Kết thúc đợt" |
| 11 | Sửa nhật ký cũ (tạo trước pha 3, mã uuid) chỉ đổi ghi chú | Mã không đổi; thời gian chạy thuần/setup cũ không bị mất |
| 12 | Lập phiếu mẫu QC (nút Đầu ca…) **trước** khi lưu nhật ký rồi lưu nhật ký | Phiếu vẫn gắn đúng nhật ký (mã NKH), không báo "đã gắn nhật ký khác" |
| 13 | Gửi lại một nhật ký vừa lưu (bấm lưu hai lần liên tiếp / mạng chậm) | Chỉ một nhật ký được tạo, không trừ NVL hai lần |
| 14 | Kết thúc LSX chưa có nhật ký nào | Báo "Cần có ít nhất một nhật ký sản xuất trước khi kết thúc LSX." |
| 15 | Kết thúc LSX còn cấp/trả NVL chưa ghi vào nhật ký | Báo "Còn cấp/trả NVL chưa được ghi vào nhật ký; hãy ghi nhật ký trước khi kết thúc LSX." |

## Hồi quy cần xem lại
- Màn Bàn giao NVL, màn LSX/lịch (`/production/runs`, `/production/schedule`) mở bình thường.
- Gợi ý lịch sử (history) vẫn lấy được thời gian chạy thuần/setup từ nhật ký cũ.
- Bằng chứng QC trên nhật ký (mở phiếu, trạng thái ký) hoạt động như cũ.

## Chạy tự động (khi cần)
Test của pha 3 nằm trong `backend/tests/test_forming_diary.py` (32 test, đã pass lúc agent chạy trong container). Nhóm test production/handover/QC còn **23 fail và 11 error có sẵn từ trước pha 3** (danh sách giống hệt bản gốc, chủ yếu ở `test_qc.py`, `test_qc_forms.py`, `test_production_history.py`, `test_production_runs.py`); chưa xử lý vì ngoài phạm vi.

## Ghi chú
- `GET /api/production/samples?journal_id=NKH_…` lọc đúng mã nhật ký nên không thấy phiếu gắn bằng ID tạm; màn nhật ký dùng `qc_evidence` trong context nên không ảnh hưởng.
- Nhật ký cũ không có dòng setup/nghỉ; chỉ nhật ký mới và nhật ký đã có `time_breakdown` mới tính lại chạy thuần.
