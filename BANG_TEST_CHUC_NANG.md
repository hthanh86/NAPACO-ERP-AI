# Bảng test chức năng hiện tại — để thống nhất spec

Ngày lập: 02/12/2026. Mục đích: đi lần lượt từng công đoạn, ghi rõ **thao tác → kết quả hiện tại → mong muốn**, để cùng chốt spec trước khi sửa code.

**Cách đọc**
- **Kết quả hiện tại** được tổng hợp từ đọc source (backend, frontend, tài liệu bàn giao). **Chưa chạy giao diện thật.** Ô nào chưa chắc ghi `(chưa xác minh)`. Khi bạn test tay thấy khác, ghi vào cột cuối, tôi sẽ sửa lại bảng.
- **Đề xuất PM**: hướng tôi muốn đổi (nếu có). Để trống nghĩa là tôi thấy ổn.
- **Mong muốn của bạn**: điền `Đồng ý` (đồng ý với kết quả hiện tại, hoặc với đề xuất PM) hoặc ghi mong muốn riêng.
- Ký hiệu mức độ: 🔴 sai/thiếu so với tiêu chí; 🟠 phức tạp cần đơn giản hóa; 🟢 ổn.

Các tiêu chí gốc: (1) mọi sản xuất đều ghi nhật ký; (2) QC có bằng chứng rõ; (3) cấp NVL có giao nhận bằng chứng; (4) truy xuất được nguồn gốc; (5) biểu mẫu theo template gsheet, tiêu chuẩn QC chỉ xem; (6) thao tác đơn giản.

---

## 0. Đăng nhập và phân quyền

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 0.1 | `/login` | Đăng nhập tài khoản ERP thường | Vào được hệ thống, phiên 8 giờ. Xem/nhập được, **nhưng không ký được** (🟠) vì thiếu bằng chứng Google của phiên | Ký bằng nhập lại mật khẩu/PIN trong phiên thường (cần bạn duyệt vì đổi bảo mật) |Ký thường mà không cần phải nhập lại mật khẩu được không?, đơn giản chỉ là có tên để lại thôi |
| 0.2 | `/login` → Đăng nhập bằng Google | Đăng nhập Google | Tạo phiên + cookie bằng chứng Google (8 giờ). Email Google phải khớp nhân viên đang hoạt động, không tự tạo tài khoản | | |
| 0.3 | Menu trái → "Kết nối Google Drive" | Kết nối Google một lần từ phiên thường | Lưu token Google theo từng người. Sau đó dùng Drive/Sheets/PDF được ở phiên thường (🟢) | | |
| 0.4 | `/users` | Gán quyền cho người dùng | Có ma trận vai trò × quyền. Gần như toàn bộ việc sản xuất dùng chung một quyền `PRODUCTION_EDIT` (🟠): kế hoạch, giữ NVL, phiếu cấp, ký cấp, ký nhận, nhật ký đều như nhau | Tách vai trò: kế hoạch / kho / kỹ thuật máy / QC (cần bạn duyệt) | Tôi nghĩ là đang tách rồi, nhưng trong quá trình phát triển tôi đang để cho role nào đó full quyền để dễ test |
| 0.5 | Menu trái | Xem menu theo quyền | Nhóm "Kế hoạch" hiện 7 mục phẳng cho ai có `PRODUCTION_EDIT`. Menu Đơn hàng và Nguyên liệu không lọc theo quyền | Menu theo vai trò + màn "Việc của tôi" | |

## 1. Dữ liệu nền (khách hàng, sản phẩm, NCC, máy, định mức, lịch)

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 1.1 | `/master/customers`, `/master/products`, `/master/suppliers` | Thêm/sửa khách hàng, sản phẩm, nhà cung cấp | Có 3 màn danh mục, phân quyền `CUSTOMER/PRODUCT/SUPPLIER_MANAGE` `(chưa xác minh chi tiết từng ô nhập)` | | |
| 1.2 | `/production/planning` → Danh mục máy | Thêm máy, đặt lịch làm việc theo máy, ngoại lệ theo ngày | Có lịch tuần theo máy, ngoại lệ theo ngày, "Nạp lịch máy đầu tiên", "Áp dụng lịch tuần cho máy đã chọn" | | |
| 1.3 | `/production/planning` → Bộ định mức | Chọn máy, vật liệu, khuôn, thêm sản phẩm, "Lưu phiên bản định mức" | Định mức được lưu theo phiên bản. Định mức chỉ là tiêu chuẩn, không bắt buộc khớp nhựa thực tế cấp | | |
| 1.4 | `/production/calendar-settings` | Đặt giờ làm/nghỉ mặc định | Có màn riêng, tách khỏi "Dữ liệu nền" (🟠 hai nơi đặt lịch) | Gộp vào một chỗ nếu người dùng thấy khó tìm | Đồng ý, gộp vào một chỗ |

## 2. Lên đơn hàng

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 2.1 | Đơn hàng → "Tạo đơn hàng" (`/?view=create`) | Chọn Khách hàng, Nhân viên kinh doanh, nhập Số PO, ghi chú | Một màn lớn, nhiều ô. Cần quyền `ORDER_CREATE`. Số PO dùng để đối soát và đặt tên file | | |
| 2.2 | Cùng màn | "+ Thêm PO" rồi "Tìm trên Google Drive" → "Chọn tệp này" | Chọn file PO từ Drive để đính vào đơn. Có thể thêm nhiều PO, xóa PO | | |
| 2.3 | Cùng màn | "+ Thêm dòng sản phẩm": nhập giá khuôn, quy cách màng nhựa, phân loại gia công, quy cách đóng gói | Mỗi dòng là một chi tiết đơn hàng (CTĐH). "Quy cách đóng gói" chỉ là ô văn bản, không có thao tác đóng gói | Cần bạn cho biết: quy cách đóng gói có cần chuẩn hóa để ra lô thành phẩm? | Hiện tại thấy OK |
| 2.3b | Cùng màn | Lưu đơn | Sinh mã đơn/CTĐH theo quy tắc cũ. Giao diện kiểu Apps Script cũ (gọi `google.script.run` qua lớp tương thích) | Không đại tu; chỉ đồng nhất vỏ điều hướng | |
| 2.4 | Đơn hàng → "Tổng quan"/"Định Hình"/"Bế" (`/?view=...`) | Xem danh sách đơn theo máy/công đoạn | "Lọc (DB)" chỉ truy vấn khi bấm. Có "Chỉnh sửa hàng loạt", "Xem SP" | | |

## 3. Đặt NVL (đơn đặt màng nhựa)

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 3.1 | Nguyên Liệu → "Tạo Đơn" (`/?view=film-create`) | Chọn nhà cung cấp, nhập khuôn (rộng, dài), khổ màng, dài màng, cavity, số SP cần làm, loại nhựa, tỷ trọng, độ dày, NG% | Hệ thống tính quy cách màng cần đặt. "Áp dụng quy cách đã tính" / "Áp dụng hết" | | |
| 3.2 | Cùng màn | "Áp dụng vào dòng số", "+ Thêm quy cách", "Lưu đơn" | Gán dòng màng vào CTĐH (`film_line_id`). Mã PO sinh theo quy tắc `PO_NVL` | | |
| 3.3 | Nguyên Liệu → "Màng Đã Đặt" (`/?view=film`) | Lọc theo NCC, trạng thái, từ/đến ngày | Danh sách PO với bộ lọc. Hủy/sửa theo quyền `FILM_PO_*` | | |

## 4. Nhận hàng NVL và IQC

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 4.1 | Nguyên Liệu → "Nhận Màng" (`/?view=film-receive`) | Tìm quy cách, chọn dòng PO, nhập ngày nhận, ngày sản xuất, số cuộn, kg, vị trí, trạng thái OK/NG, ghi chú | Mã nhập `N_NVL_yymmdd_NN`. NG bắt buộc ghi chú. "Lưu Tạm" rồi "Lưu Tổng". **Không có ô số lô của NCC, không đính chứng từ NCC** (🔴) | Thêm số lô NCC + đính phiếu giao/COA (cần migration, cần bạn duyệt) | Tạm như hiện tại thấy ổn |
| 4.2 | `/qc/create` → loại "QC NVL" | Chọn lô nhập, mở phiếu theo template, nhập kết quả, ký, chọn thư mục Drive, "Tạo Phiếu" | Chỉ chọn được lô nhập trong 14 ngày, chưa có IQC. IQC tách rời màn nhận hàng (🟠). Lô nhận OK nhưng chưa IQC **vẫn cấp được**, chỉ cảnh báo khi giữ | Cho QC mở IQC ngay từ dòng vừa nhận. Quyết định: IQC có phải điều kiện chặn cấp? | Cho mở IQC luôn cũng được. Nhưng IQC không phải điều kiện chặn cấp, chỉ là có ghi nhận IQC thôi |
| 4.3 | Cùng màn | Lô NG khi nhận | Vẫn dùng được nếu IQC sau đó OK | | |
| 4.4 | Nguyên Liệu → "Tồn Kho" (`/?view=film-stock`) | Lọc theo độ dày, khổ, trạng thái, NCC | Hiện tồn = nhập − cấp + trả đã xác nhận, kèm IQC-OK/không đạt/chưa. Giới hạn 1.000 dòng. **Không hiện phần đã giữ/khả dụng** (🟠). Kho xác nhận nhận trả tại đây | Hiện thêm cột "đã giữ" và "khả dụng" | Đúng, nên bổ sung thêm cả Đã Cấp?. Và từ đây mình cũng có thể có chức năng giữ và cấp luôn cho đơn nào đó cho tiện |

## 5. Chuẩn bị nhựa (giữ NVL cho kế hoạch)

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 5.1 | Kế hoạch → "Chuẩn bị nhựa" (`/production/materials`) | Tìm CTĐH → "Tìm nguồn" → chọn lô OK → nhập kg → "Lưu" (xác nhận cảnh báo) | Tạo "phần giữ theo CTĐH". Giữ chưa phải cấp, chưa trừ tồn. **Nhập kg lần 1** (🟠) | Gộp với bước bố trí (nhập kg một lần) | Bước bố trí là ở đâu, hãy ghi cụ thể hơn để ra bước bố trí |
| 5.2 | Cùng màn | Xem "Lần cấp / số dư tại máy" và "Truy vết cấp / trả / chuyển" | Có dialog truy vết lịch sử cấp/trả/chuyển của **một phần giữ**. Chưa có truy xuất xuôi/ngược toàn chuỗi | Xem mục 15 | |
| 5.3 | Cùng màn | Lập phiếu cấp từ phần giữ | Phải chọn LSX **đã phát**. Nhập lại kg (**lần 3**). Có sẵn API lập nhanh theo LSX (`from-run`) | Nút "Cấp nhanh phần còn lại" | |

## 6. Lập kế hoạch định hình

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 6.1 | Kế hoạch → "Định Hình" (`/production/schedule`) | Chọn khoảng ngày → Tải → chọn CTĐH, định mức, nguồn nhựa → "Tính thử" | Hiện Gantt. Cảnh báo phải xác nhận. Không đặt giờ bắt đầu trong quá khứ | | |
| 6.2 | Cùng màn | "Lưu" | Lưu LSX nội bộ, **chưa phát**; chưa cấp, chưa chạy mẫu, chưa ghi sản xuất | | |
| 6.3 | Cùng màn | Sửa/Chuyển máy → Tính thử → Lưu | Lưu phiên phân công. Đổi máy/số lượng sau phát phải qua kế hoạch, giữ phần đã làm | | |
| 6.4 | Cùng màn | Chốt đầu ngày, so sánh kế hoạch với thực tế | Có. Màn lớn, trộn Gantt + chốt ngày + so sánh (`schedule.js` ~148KB) | Chỉ ghi nhận, chưa đề xuất tách | Kế hoạch dự kiến được lưu lần đầu trong ngày, sau có thay đổi sẽ là lưu thêm kế hoạch thay đổi kèm lý do. Và tôi mong muốn nếu như phần nhật ký không khớp với kế hoạch thì màn kế hoạch có nút update theo thực tế. Click nút này thì những CTĐH trong kế hoạch mà nhật ký đã ghi nhận thì update theo để từ đó người lập kế hoạch update tình trạng và lập kế hoạch tiếp |
| 6.5 | Kế hoạch → "Bế Dán · Chưa triển khai" | Mở | Trang thông báo chưa triển khai, vẫn chiếm chỗ trong menu (🟠) | Ẩn khỏi menu cho tới khi làm | |

## 7. Phát LSX và lần chạy

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 7.1 | Kế hoạch → "Lần chạy / nhật ký ca" (`/production/runs`) | Tìm → mở lệnh → "Phát lệnh" | Cấp mã `LSX_YYMMDD_NNN` theo ngày phát; lưu người/thời điểm/bản chụp. Phát lại không đổi mã | | |
| 7.2 | Cùng màn | "+ Bố trí từ phần giữ" / "Lưu bố trí nguồn" | **Nhập kg lần 2** (🟠) | Gộp vào bước giữ nhựa | |
| 7.3 | Cùng màn | "Chốt ca mới", "Lưu / chốt ca", nhập ID nhật ký hút/công đoạn | Màn kiểu kỹ thuật: nhập tay ID nhật ký, chạy thuần, setup, hao hụt % (🟠). Nhật ký chính nên ghi ở màn "Nhật ký định hình" | Chỉ giữ ở `runs` các việc quản lý; bỏ nhập ID tay | |
| 7.4 | Cùng màn | Xem trạng thái lệnh đang ở bước nào | **Không có thanh trạng thái / chỉ dẫn bước kế tiếp** (🟠) | Thanh trạng thái Giữ → Phát → Cấp → Ký → Mẫu → Nhật ký | |
|
=> Mục 7 này tôi mong muốn search ra nhật ký của các LSX
1. Chọn xem LSX => hiển thị danh sách nhật ký từng lần của LSX đó
2. Click xem/sửa ca thì hiển thị thông tin chi tiết của lần ghi nhật ký đó
3. ID nhật ký hút / ca: tôi muốn sinh theo quy tắc: NKH_yymmdd_xx
4. Thời gian chạy thuần = end-start. Thời gian setup máy tính riêng, ngoài ra thời gian nghỉ khác phát sinh nên được tính riêng
5. Trọng lượng bìa nên tính theo gram, các thông tin khác là số thì nên làm tròn 2 số sau dấu thập phân
|

## 8. Cấp NVL, ký cấp, ký nhận

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 8.1 | `/production/handovers` (**không có trong menu** 🟠) | Mở phiếu cấp nháp | Hiện nội dung phiếu. Nháp giữ cam kết nhưng chưa xuất kho | Thêm vào menu | Đồng ý|
| 8.2 | Cùng màn | Người cấp vẽ chữ ký → "Xác nhận và ký" | Cần phiên Google còn hạn. Gọi 2 API (`confirm-signature`, `sign`). Kiểm tra quyền kho, tồn, lô trong transaction; tạo 1 giao dịch cấp. NVL ở trạng thái chờ bàn giao | Ký bằng mật khẩu/PIN (xem 0.1) | |
| 8.3 | Cùng màn | Người nhận đăng nhập tài khoản mình → ký nhận | Ghi danh tính, thời điểm, phiên, nét ký, hash. Không tự lấy tài khoản người cấp làm người nhận, **nhưng không có kiểm tra người cấp ≠ người nhận** ngoài việc này `(chưa xác minh trường hợp cùng tài khoản)` | Backend bắt buộc khác người | |
| 8.4 | Cùng màn | Người nhận xác nhận số kg | Người nhận ký đúng số kg trên phiếu. **Không nhập kg thực nhận, không ghi lệch** (🔴) | Ô "kg thực nhận" + lý do khi lệch | |
| 8.5 | Cùng màn | Đính ảnh cân/nhãn lô | **Không có** (🔴) | Đính ảnh qua staging + worker Drive của QC | Đồng ý cho phép nhưng không bắt buộc |
| 8.6 | Cùng màn | In phiếu bàn giao | Chỉ ra HTML có nút In, vẽ chữ ký bằng SVG. Không PDF, không theo template gsheet (🔴) | PDF theo template gsheet | Cho phép phiếu được up lên folder driver chỉ định giống chức năng IQC |
| 8.7 | Cùng màn | Sửa giờ sau khi ký | Được sửa, có lịch sử sửa và ký xác nhận lại | | |
| 8.8 | Cùng màn | Trả nhựa dư về kho | Trả = phiếu chờ kho; kho xác nhận ở Tồn Kho mới tăng tồn. **2 bước thủ công** (🟠) | Nút "Trả nhựa dư & kết thúc" trong nhật ký | |

## 9. Kiểm mẫu trước chạy (đợt và phiếu mẫu)

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 9.1 | QC → "Kiểm mẫu trước chạy" (`/production/samples`) | "Tìm LSX đã phát" → chọn phân công → "Mở đợt · Chạy mẫu mới" | Kiểm tra máy/CTĐH và NVL đã ký nhận còn dùng được. Đợt có hạn và bản chụp cấu hình | | |
| 9.2 | Cùng màn | Chọn template Drive, nhập kết quả từng tiêu chí, chọn thư mục Drive, "Lưu nháp" / "Xác nhận lưu và ký" | **Tiêu chuẩn và phương pháp sửa được trên phiếu** và ghi vào PDF (🔴). Màn còn ghi tiêu chuẩn "tùy chọn" | Khóa chỉ xem, lấy từ template đã duyệt | |
| 9.3 | Cùng màn | Kỹ thuật, tổ trưởng, QC ký từng người | Mỗi vai trò chọn vai trò rồi ký riêng; cần Google. 8–10 thao tác cả chu trình (🟠) | Gộp mở đợt + lập phiếu một thao tác; ký song song | Tạm như hiện tại thấy OK |
| 9.4 | Cùng màn | Kết luận Đạt / NG + Cho chạy lọc / NG Dừng | Đạt + đủ xác nhận: chạy hàng loạt. NG Dừng, thiếu ký, nháp, hủy: chặn (đường chạy hàng loạt và cắt/ép biên) | | |
| 9.5 | Cùng màn | "Kiểm tra điều kiện chạy", "Đóng đợt chạy" | Có. Đợt hết hạn/đóng thì phải mẫu mới | | |
| 9.6 | Nhật ký định hình khi chưa có phiếu mẫu ký | Lưu nhật ký | **Vẫn lưu được** (`evidence_optional`), chưa có cờ "thiếu bằng chứng" (🔴 so với quyết định đã chốt) | Gắn cờ + danh sách bổ sung | Vẫn cho phép lưu rồi bổ sung sau cũng được. Do đó có thể gắn cờ vào để nhắc nhở bổ sung|

## 10. Nhật ký định hình (ghi hàng ngày)

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 10.1 | Kế hoạch → "Nhật ký định hình" (`/production/forming`) | Bước 1: chọn máy, chọn rõ LSX | Danh sách đúng phân công, đã phát, CTĐH còn thực hiện. Không ép thứ tự kế hoạch | | |
| 10.2 | Cùng màn | Bước 2: "Ghi nhật ký" | Điền sẵn ngày/giờ, máy, CTĐH, mẫu, lô. Ô giờ có cả giây (🟠) | Bỏ giây | |
| 10.3 | Cùng màn | Nhập 5 ô bắt buộc: bìa tốt, bìa NG, tốc độ, kéo màng, khối lượng bìa | Tốc độ, kéo màng, khối lượng bìa bắt buộc ở backend. Giá trị điền sẵn từ lần trước/kế hoạch. Số làm tròn tối đa 2 chữ số thập phân | | |
| 10.4 | Cùng màn | Bảng "NVL theo lô đã ký nhận" | Bảng 7 cột, 2 tab "Tiêu Hao / KG Cuối Kỳ"; mỗi lô một ô kg cuối kỳ; công thức đối soát hiển thị 3 ô chỉ đọc (🟠) | Một ô "kg cuối kỳ"/lô, ẩn phần suy ra | Hiện tại thấy OK, không cần sửa|
| 10.5 | Cùng màn | Chọn "Tiếp tục" hoặc "Kết thúc đợt" → "Lưu nhật ký" | Tổng khoảng 9–10 thao tác cho 1 LSX 1 lô. Nhiều CTĐH ghép/nhiều lô thì thêm ô. Thuật ngữ "đợt", "CTĐH", "phiếu mẫu căn cứ" (🟠) | Thuật ngữ tiếng xưởng | chưa hiểu ý lắm, nhưng Hiện tại thấy OK, không cần sửa |
| 10.6 | Cùng màn | Thêm nút "Đầu ca / Giữa ca / Cuối ca" (kiểm mẫu) | Tùy chọn, 3 nút ở đầu form, mở phiếu QC theo template | | |
| 10.7 | Cùng màn | Sửa nhật ký cuối còn đủ điều kiện | Có nút sửa. **Thay đổi dở trong working tree** cho phép mở lại đợt khi sửa nhật ký đã "Kết thúc đợt"; chưa test | Cần bạn quyết giữ/hoàn thiện/bỏ | Cần mô tả rõ nội dung như nào để quyết định hoàn thiện hay bỏ |
| 10.8 | Cùng màn | Ghi trùng khoảng giờ trên một máy, hoặc cùng LSX ở hai máy | Bị chặn theo quy tắc nghiệp vụ (trừ nhóm chạy ghép) | | |
| 10.9 | Máy chạy mà **không có nhật ký** | Không làm gì | Không có cảnh báo, không nhắc, không danh sách "nhật ký thiếu" (🔴). Dữ liệu thiếu chỉ hiện "Chưa có dữ liệu" | Cảnh báo ca đã qua thiếu nhật ký; danh sách cho quản lý | |
| 10.10 | Văn phòng nhập thay kỹ thuật | Nhập nhật ký | Nhập được nếu có `PRODUCTION_EDIT`. **Không ghi cờ "nhập thay"** `(chưa xác minh)` | Ghi người nhập + cờ nhập thay | Không cần ghi nhập thay đâu, chỉ là bổ sung thông tin thôi. Khi nào phát sinh sự cố cần kiểm soát thì sẽ cân nhắc sau|

## 11. Đối soát NVL theo ca, nghỉ/chạy tiếp, kết thúc

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 11.1 | Nhật ký | Nhập tiêu hao **hoặc** kg cuối kỳ | Backend kiểm vế còn lại: đầu kỳ + nhận thêm − trả/chuyển − tiêu hao = cuối kỳ. Chỉ dùng nguồn đã ký nhận | | |
| 11.2 | Nhật ký → "Sau nhật ký này" | Nghỉ / chạy tiếp | Nghỉ trong cùng đợt không tạo LSX mới. Nghỉ trưa không tự tách. Qua ngày ghi nhật ký khác cùng LSX | | |
| 11.3 | `runs` → "Kết thúc lần chạy" (hoặc "Kết thúc đợt" trong nhật ký) | Kết thúc định hình khi còn dư NVL | **Bị chặn** nếu còn số dư theo lô ≠ 0, bàn giao nháp/chờ nhận, trả chờ kho. Không tự trả kho. Công nhân phải thoát ra trả/chuyển nhựa rồi quay lại (🟠) | Nút "Trả nhựa dư & kết thúc" | Kể cả còn tồn nhựa vẫn có thể kết thúc được. Sau khi kết thúc có thể không trả nhựa ngay mà dùng cho đơn khác phù hợp, do đó nên xem xét phương án tùy chọn là chuyển số dư đó sang đơn khác khi kết thúc hoặc trả nhựa |
| 11.4 | Cùng màn | Kết thúc khi chưa có ca nào đã chốt | Bị chặn (cần ít nhất một ca đã chốt) | | Chỗ này chưa hiểu ý, Nếu là 1 record ghi nhật ký thì vẫn có thể kết thúc luôn. Nhưng nếu không phải thì hãy ví dụ cụ thể để xác nhận lại |

## 12. Cắt và ép biên

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 12.1 | `runs` → "Cắt / Ép biên từ nhật ký hút" | Chọn nhật ký hút nguồn → tạo xử lý cắt/ép biên | Giữ nguồn hàng thực tế, tuyến, lượng tốt còn lại, phân công, mẫu công đoạn. Có thể chạy song song với hút tiếp theo | | Nhật ký Cắt và Ép biên là khác nhau. Cắt xong mới ép biên được. Tạm hold lại, khi nào làm tới sẽ gửi chi tiết|
| 12.2 | Cùng màn | Nhập nhật ký cắt/ép biên | Chưa có luồng nhập nhanh như nhật ký hút; còn nhập ID tay (🟠) | Màn nhật ký riêng giống nhật ký hút | |
| 12.3 | Cùng màn | Sản lượng cắt/ép biên | **Không cập nhật** `OrderLine.produced`; `produced` chỉ cộng từ bìa tốt nhật ký hút | Quyết định: thành phẩm tính ở công đoạn nào? | Vì ép biên là sau khi cắt nên công đoạn thành phẩm là ở ép biên xong |

## 13. QC phiếu thường (IQC, đầu/giữa/cuối ca)

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 13.1 | QC → "Tạo Phiếu QC" (`/qc/create`) | Chọn loại kiểm tra + đối tượng → "Tìm đối tượng" | 4 loại: QC NVL, QC ĐẦU CA, GIỮA CA, CUỐI CA. Chọn đối tượng bằng ô select 5 dòng, không quét mã | Tìm nhanh/quét mã | |
| 13.2 | Cùng màn | Tự mở dialog theo template duy nhất | Nhập số lượng, kết quả từng tiêu chí, kết luận, ghi chú, ký canvas → "Áp dụng kết quả" | | |
| 13.3 | Cùng màn | "Mở Drive · Chọn thư mục cha" | **Bắt buộc chọn mỗi phiếu**, không nhớ lần trước, chỉ duyệt từng cấp (🟠) | Nhớ thư mục mặc định theo người | |
| 13.4 | Cùng màn | "Tạo Phiếu" / "Tạo phiếu tiếp theo" | Gom lô tối đa 10 phiếu (chỉ IQC NVL). Phiếu xử lý nền (PENDING/PROCESSING/COMPLETED), tự làm mới 5 giây | | |
| 13.5 | Cùng màn | Tổng số vùng thao tác | 3 vùng (form → dialog nhập → dialog Drive); ghi chú nằm hai nơi (🟠) | Gom thành một màn | |
| 13.6 | QC → "Danh sách QC" (`/qc/list`) | Xem phiếu | Có link "Mở bằng chứng" sang thư mục Drive. **Không hiện danh sách file, hash, giờ từng file trong ERP** (🟠 tiêu chí 2) | Danh mục file bằng chứng trong ERP | Như hiện tại thấy OK |
| 13.7 | Cùng màn | Xuất PDF | PDF lưu ở Drive, có chữ ký ghép, metadata người ký + hash nội dung. Hash PDF cuối không lưu | Lưu hash PDF cuối | Chưa rõ lưu hash thì có giải quyết được vấn đề gì khác không |
| 13.8 | Cùng màn | Bằng chứng trên Drive bị xóa | Hồ sơ vẫn COMPLETED, ghi "đã bỏ qua" (🔴) | Cảnh báo thay vì im lặng | |
| 13.9 | Cùng màn | Chụp ảnh trực tiếp | Chưa có; chỉ chọn file từ máy | | |
| 13.10 | QC → "Tạo Phiếu NCR/CAPA" | Mở | Chỉ là trang "Đang phát triển" | Chỉ viết spec | |

## 14. Template QC (file gsheet tiêu chuẩn)

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 14.1 | QC → "Quản lý Template QC" (`/qc/templates`) | Đăng ký file gsheet, "Đọc Google · Đề xuất mapping" | Cần quyền `QC_TEMPLATE_MANAGE` (chưa cấp cho vai trò nào mặc định). Đọc tab đầu tiên, tối đa 500×60 ô. Mapping đề xuất bằng nhãn/cấu trúc | | |
| 14.2 | Cùng màn | Chỉnh từng ô trên preview, "Lưu · Phê duyệt và kích hoạt" | Một lần lưu duyệt luôn. Sau duyệt khóa mapping/snapshot, muốn đổi phải tạo version mới **dùng Spreadsheet ID khác** | | |
| 14.3 | File gsheet gốc trên Google | Người khác sửa file gốc | ERP **không đặt quyền chỉ-xem** lên file Google. Chỉ phát hiện khi quản lý bấm "Kiểm tra nguồn", khi đó template tự INACTIVE (🟠) | Quyết định: có cần khóa quyền ghi file trên Drive không? | Có, không được ghi đè lại template |
| 14.4 | Nhập phiếu theo template | Người QC sửa ô tiêu chuẩn / phương pháp | **Sửa được và được lưu/ghi PDF** (🔴 trái tiêu chí 5) | Chỉ xem | |
| 14.5 | Nhập phiếu | Chọn Đạt/Không đạt | Người dùng tự chọn; ERP không tự so giá trị đo với dung sai | Gợi ý "ngoài dung sai" khi mapping có ngưỡng số | |

## 15. Truy xuất nguồn gốc

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 15.1 | (không có màn) | Từ một lô NVL tìm mọi LSX/thành phẩm đã dùng (**xuôi**) | **Chưa có** (🔴). Dữ liệu nối được qua `receipt_id` nhưng chưa có API/màn | Màn "Truy xuất" một ô nhập mã | |
| 15.2 | (không có màn) | Từ LSX/nhật ký/lô thành phẩm tìm lô NVL, NCC, IQC (**ngược**) | **Chưa có**. Chỉ xem được từng đoạn: số dư theo LSX/lô, tóm tắt LSX, truy vết cấp/trả của một phần giữ | | |
| 15.3 | Nhận hàng | Tra theo số lô của NCC | Không có trường số lô NCC; mã nhập nội bộ đóng vai trò mã lô | | NCC nhựa thường căn cứ vào ngày sản xuất và quy cách để truy vết => tương đương với lô |
| 15.4 | (không có) | Lô thành phẩm | **Chưa có** mã lô thành phẩm | Sinh mã lô từ nhật ký chốt | Vậy sẽ sinh theo quy tắc gì, trên tem sản phẩm sẽ ghi nội dung là gì? Lô thành phẩm: xxxyyyzzz? Hay nên ghi như nào? |

## 16. Thành phẩm, đóng gói, giao hàng

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 16.1 | (không có màn) | Nhập kho thành phẩm | **Chưa có** bảng/API/màn. "Thành phẩm" chỉ là số bìa tốt cộng dồn theo nhật ký hút | Làm trong đợt này (đã chốt) | |
| 16.2 | (không có màn) | Đóng gói, thùng/pallet | Chỉ có ô văn bản "Quy cách đóng gói" trong đơn và mục "Bao bì & Đóng gói" trong biểu mẫu QC | Chỉ viết spec | |
| 16.3 | (không có màn) | Xuất giao hàng | `OrderLine.delivered` chỉ nhập từ dữ liệu cũ, không có luồng ghi mới | Chỉ viết spec | |

## 17. Bế Dán (hộp nhựa)

| # | Màn hình | Thao tác | Kết quả hiện tại | Đề xuất PM | Mong muốn của bạn |
|---|---|---|---|---|---|
| 17.1 | `/production/be-dan` | Mở | Báo "chưa triển khai". Công đoạn trong code chỉ có `forming`, `cutting`, `edge` | Chỉ viết spec đợt này | |
| 17.2 | Đơn hàng → "Bế" (`/?view=be`) | Xem | Màn theo luồng đơn hàng cũ `(chưa xác minh)` | | |

---

## Câu hỏi mở (cần bạn trả lời để chốt spec)

1. **IQC có là điều kiện chặn cấp không?** Hiện lô nhận OK nhưng chưa IQC vẫn cấp được (4.2).
=> IQC không phải điều kiện chặn, Ok hay Ng vẫn cấp được, cái đó sẽ do người cấp chịu trách nhiệm
2. **Thành phẩm tính ở công đoạn nào** khi có cắt/ép biên: số bìa tốt khi hút, hay số sau cắt/ép biên (12.3)?
=> Thành phẩm sẽ là ở khâu ép biên nếu sản phẩm có ép biên
Hoặc sẽ chỉ tới khâu cắt nên sản phẩm đó không cần phải ép biên
Tùy con hàng mà có ép biên hay không
3. **Khóa file gsheet trên Drive:** ERP có cần tự đặt quyền chỉ-xem cho file template không, hay chỉ cảnh báo khi file đổi (14.3)?
=> Có, với template thì chỉ xem thôi
4. **Ký bằng mật khẩu/PIN** thay vì bằng chứng Google ở phiên thường (0.1, 8.2): đồng ý không?
=> Đồng ý
5. **Phần sửa nhật ký đang dở** (10.7): giữ, hoàn thiện hay bỏ?
=> Chưa hiểu rõ lắm, cần mô tả rõ hơn, ví dụ rõ hơn
6. **Tách vai trò** (0.4): kế hoạch / kho / kỹ thuật máy / QC — bạn muốn vai trò nào, và ai được ký cấp, ký nhận?
=> Ký cấp cho sản xuất thì Kế hoạch, kho, QC đều được
=> Ký nhận NVL từ NCC thì Kế hoạch, kho, QC đều được nhưng phía nội bộ nhận NVL để chạy máy thì ký nhận sẽ là kỹ thuật máy