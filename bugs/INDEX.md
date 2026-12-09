# Danh mục bug NAPACO ERP

Quy tắc: tra bảng này (và grep thư mục `bugs/`) trước khi sửa lỗi mới. Bug lặp lại hoặc có thêm biểu hiện thì ghi tiếp vào "Nhật ký phát hiện" của file cũ; chỉ tạo bug mới khi nguyên nhân gốc khác, rồi ghi "Liên quan".

Trạng thái: `mở` · `đã sửa` (chờ người dùng test) · `đã xác nhận` · `tái phát`

| Mã | Tiêu đề | Module | Trạng thái | Liên quan |
|---|---|---|---|---|
| [BUG-0001](BUG-0001-cap-vuot-phan-giu.md) | Lập phiếu cấp vượt số kg giữ không có cách lấy thêm từ kho | Vật tư / Phân bổ NVL | đã sửa | — |
| [BUG-0002](BUG-0002-ma-phieu-cap-uuid.md) | Mã phiếu cấp/trả MV_CAP/MV_TRA dùng UUID | Vật tư / Phân bổ NVL | đã sửa | BUG-0004 |
| [BUG-0003](BUG-0003-gia-tri-0E-8.md) | Ô "Phần giữ còn lại" hiện 0E-8 (quá 2 số thập phân) | Vật tư / Phân bổ NVL | đã sửa | — |
| [BUG-0004](BUG-0004-nhat-ky-dinh-hinh-id-uuid.md) | Nhật ký định hình cũ mang id UUID thay vì NKH_yymmdd_xx | Sản xuất / Nhật ký định hình | đã sửa | BUG-0002 |
| [BUG-0005](BUG-0005-nhat-ky-thieu-kg-tieu-hao.md) | Lịch sử nhật ký định hình thiếu số kg tiêu hao của lần chạy | Sản xuất / Nhật ký định hình | đã sửa | — |
| [BUG-0006](BUG-0006-tab-ke-hoach-mau-va-thong-bao.md) | Tab Kế hoạch ban đầu / Thay đổi trong ngày: màu tab và thông báo sai | Sản xuất / Kế hoạch (DH-01) | đã sửa | — |
| [BUG-0007](BUG-0007-thay-doi-trong-ngay-khong-dong-bo-thuc-te.md) | Tab Thay đổi trong ngày không tự đồng bộ thực tế; nút Cập nhật theo thực tế bị khóa | Sản xuất / Kế hoạch (DH-01) | đã sửa | BUG-0008 |
| [BUG-0008](BUG-0008-xem-gantt-ngay-khac-van-hien-ke-hoach-hien-tai.md) | Chọn ngày bắt đầu khác hôm nay, Gantt vẫn hiện kế hoạch hiện tại | Sản xuất / Kế hoạch (DH-01) | đã sửa | BUG-0007 |
| [BUG-0009](BUG-0009-ctdh-cho-xep-van-hien-ctdh-da-co-lsx.md) | CTĐH chờ xếp vẫn hiện CTĐH đã nằm trong LSX đang chạy trên Gantt | Sản xuất / Kế hoạch (DH-01) | đã sửa | BUG-0007 |
| [BUG-0010](BUG-0010-bo-xac-nhan-va-nut-tinh-thu-man-ke-hoach.md) | Bỏ hộp xác nhận (bỏ nháp, lưu kế hoạch) và nút Tính thử/Đổi kỳ tính/Thêm lần chạy đã có | Sản xuất / Kế hoạch (DH-01) | đã sửa | — |
| [BUG-0011](BUG-0011-cap-nhat-thuc-te-khong-hien-lai-ctdh-cho-xep.md) | Cập nhật theo thực tế: LSX rời kế hoạch không hiện lại ở CTĐH chờ xếp; bỏ khối Chế độ | Sản xuất / Kế hoạch (DH-01) | đã xác nhận | BUG-0007, BUG-0009 |
