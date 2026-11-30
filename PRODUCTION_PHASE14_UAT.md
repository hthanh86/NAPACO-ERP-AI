# Hướng dẫn test quy trình sản xuất từ dữ liệu trống

Cập nhật 29/11/2026. Địa chỉ: http://127.0.0.1:8000/?view=index (mở bằng `Mo ung dung.command`, đăng nhập bằng tài khoản trong `.local-admin.txt`).

> Hướng dẫn này viết theo màn hình và code hiện tại, **chưa được chạy thử trên giao diện sau khi dọn dữ liệu**. Nếu một nút hoặc tên trường khác với mô tả, ghi lại bước đó để chỉnh tài liệu. Các bước đánh dấu **[MỚI]** là hành vi vừa sửa ngày 29/11, cần kiểm tra kỹ.

## 0. Trạng thái dữ liệu sau khi dọn

Sao lưu trước khi xóa: `backups/napaco-20261129-115605.sql.gz`. Khôi phục khi cần bằng `scripts/manage.py` (xem `Huong dan chay va chuyen doi local.md`).

| Còn giữ | Đã xóa |
|---|---|
| Khách hàng (184), sản phẩm (2141) | Đơn hàng, chi tiết đơn (CTĐH) |
| Người dùng, phân quyền, cấu hình hệ thống, Google | Đơn đặt màng, phiếu nhận, phiếu cấp/trả, sổ tồn |
| Máy (DH-01, DH-02, DH-03, BC-01, BC-02) | LSX, kế hoạch, bản chốt đầu ngày, phân công, đợt/mẫu |
| Định mức sản xuất (9 bản) | Nhật ký định hình/cắt/ép biên, phiếu QC |
| Danh mục màng (13), nhà cung cấp (5), template QC (5) | Audit, khóa yêu cầu, bộ đếm mã (PO_NVL, DN, N_NVL, CT, DH, LSX, QC… bắt đầu lại; bộ đếm KH, DM giữ) |
| Dữ liệu gốc trong bảng nhập cũ (khách hàng, sản phẩm, máy, nhân viên) | Dòng nghiệp vụ trong bảng nhập cũ |

Lưu ý:
- Định mức `THUCHANH-AB-PP-1511` và hai người ký giả `TH_AB_ISSUER`, `TH_AB_RECEIVER` là dữ liệu thực hành cũ còn lại. Test thật nên dùng định mức `DM_261116_0x`; người ký giả chỉ dùng khi chưa có hai tài khoản Google thật.
- Máy: DH-01 sẵn sàng, DH-02 đang chạy, DH-03 bảo trì. Test nên dùng DH-01 (và DH-02 nếu cần máy thứ hai). Nếu DH-02 không chọn được vì đang ở trạng thái máy khác, báo lại để xử lý, không tự sửa dữ liệu máy.
- Mã mới sinh từ số 001 theo ngày test. Không nhập tay mã chính thức.

## 1. Chuẩn bị

1. Khởi động: mở Docker Desktop → `Mo ung dung.command`.
2. Nhấn Cmd + Shift + R để tải lại trang sau mỗi lần backend được build lại.
3. Cần ít nhất **hai người dùng khác nhau** để ký cấp và ký nhận (một người cấp, một người nhận đăng nhập Google của mình). Nếu chưa cấu hình Google, dùng hai người ký giả và ghi chú đây là kiểm thử.
4. Chọn sẵn 2 sản phẩm có định mức trong danh sách định mức (gợi ý: `DM_261116_02` PP 0.6×580×660 và `DM_261116_01` PET 0.4×520×600). Ghi mã sản phẩm đã chọn vào bảng ghi chép ở cuối tài liệu.

## 2. Đơn hàng

Vào **Đơn Hàng → Tạo đơn hàng**.

| Bước | Thực hiện | Kết quả cần thấy |
|---|---|---|
| 2.1 | Tạo **PO A** (số PO `TEST-A-…`): chọn một khách hàng, một sản phẩm đã chọn ở bước 1.4, số lượng 200, ngày giao 3–5 ngày tới. | Lưu thành công, sinh mã CTĐH `CT_YYMMDD_01`. |
| 2.2 | Tạo **PO B** cùng sản phẩm, số lượng 100. | Mã CTĐH `CT_YYMMDD_02`. |
| 2.3 | Tạo **PO C** sản phẩm thứ hai, số lượng 150. | Mã CTĐH `_03`. |
| 2.4 | Vào danh sách **Định Hình**, lọc theo số PO `TEST-`. | Thấy 3 dòng, trạng thái chờ. Đối chiếu số lượng và ngày giao. |

## 3. Đặt và nhận nguyên liệu (màng)

| Bước | Màn hình | Thực hiện | Kết quả cần thấy |
|---|---|---|---|
| 3.1 | **Nguyên Liệu → Tạo Đơn** | Chọn nhà cung cấp, thêm quy cách phù hợp với định mức (độ dày × khổ), nhập số kg đủ cho A, B (khoảng 25 kg) và C (khoảng 15 kg). Gán CTĐH A, B, C vào các dòng quy cách. Lưu. | Sinh `PO_NVL_…` và `DN_…` (xem ở **Màng Đã Đặt**). |
| 3.2 | **Nguyên Liệu → Nhận Màng** | **Chọn nhận** trên DN vừa tạo, nhập ngày nhận, số cuộn, kg, vị trí, OK → **Lưu Tạm** → **Lưu Tổng**. | Sinh lô `N_NVL_…`; đơn chuyển trạng thái nhận. |
| 3.3 | **Tồn Kho** | Tìm lô vừa nhận. | Tồn bằng số kg nhận. |
| 3.4 | Nếu có bước IQC/kiểm tra nhận | Đặt kết quả đạt (OK). | Lô OK mới được giữ cho CTĐH ở bước sau. |

## 4. Giữ nhựa cho CTĐH

Vào **Kế hoạch → Chuẩn bị nhựa**.

1. Tìm CTĐH A (`CT_…_01`) → **Phân bổ / cấp / trả** → giữ lô vừa nhận cho A với số kg cần (ví dụ 10).
2. Làm tương tự cho B (ví dụ 5) và C (ví dụ 8).
3. Kết quả: mỗi CTĐH có phần giữ; tồn khả dụng của lô giảm tương ứng. Giữ chưa phải cấp hay ký nhận.

## 5. Lập kế hoạch (Định Hình)

Vào **Kế hoạch → Định Hình**.

| Bước | Thực hiện | Kết quả cần thấy |
|---|---|---|
| 5.1 | Chọn khoảng ngày giao bao gồm 3 CTĐH → **Tải phạm vi** → chọn lọc **Đã giữ nhựa** → **Tìm CTĐH**. | Hiện A, B, C. |
| 5.2 | Tích A và B → **Tạo lần chạy / Ghép CTĐH** → **Chọn định mức** → chọn bản phù hợp sản phẩm. Máy `DH-01`. Chia sản lượng A=200, B=100. Nhập kg bố trí theo lô đã giữ. | Máy, bước kéo, giây/chu kỳ, kg/bìa điền sẵn từ định mức. |
| 5.3 | Tích C → tạo lần chạy riêng, cũng máy `DH-01`. | LSX nháp thứ hai. |
| 5.4 | **Đưa vào bản nháp** → xếp thứ tự **A+B trước, C sau** → **Tính thử** → **Lưu kế hoạch** → xác nhận các cảnh báo. | Biểu đồ có phần dự kiến. Đưa vào bản nháp chưa phải lưu database. |
| 5.5 | **Chốt bản đầu ngày** → ghi chú → **Chốt và giữ nguyên**. | Bản đầu ngày được giữ để so sánh sau này. |

## 6. Phát LSX

1. Bấm thanh LSX trên biểu đồ → **Phát lệnh** → **Xác nhận**. Làm cho cả hai LSX.
2. Kết quả: có mã chính thức `LSX_YYMMDD_001` (A+B) và `LSX_YYMMDD_002` (C). Lưu kế hoạch và phát lệnh là hai thao tác khác nhau.

## 7. Cấp và ký nhận nguyên liệu

Vào **Kế hoạch → Chuẩn bị nhựa** → **Phân bổ / cấp / trả** → **Lập phiếu cấp từ phần giữ**.

1. Nhập kg → **Tìm LSX** → chọn đúng mã LSX → **Lưu**. Làm cho cả hai LSX.
2. Mở phiếu (**Phiếu bàn giao**): người cấp ký; **người nhận đăng nhập tài khoản của mình** rồi ký nhận.
3. Kết quả: phiếu nháp chưa xuất kho; ký cấp xuất kho một lần; ký nhận mới cho phép dùng NVL. Ký nhận lại không trừ tồn thêm.

## 8. Mở đợt và kiểm mẫu trước chạy

Vào **Kế hoạch → Kiểm mẫu trước chạy**.

1. Tìm đúng mã LSX → chọn LSX và phân công `DH-01` → nhập thời điểm hết đợt và lý do → **Mở đợt · Chạy mẫu mới**.
2. Chọn template QC → nhập số mẫu, kết quả, kết luận → lưu phiếu → kỹ thuật và QC ký.
3. Kết quả: phiếu Đạt có đủ hai xác nhận mới cho chạy hàng loạt.

## 9. Nhật ký định hình, hàng đợi của máy **[MỚI]**

Vào **Kế hoạch → Nhật ký định hình** → chọn máy `DH-01`.

| Bước | Thực hiện | Kết quả cần thấy |
|---|---|---|
| 9.1 | Quan sát danh sách LSX của máy. | Thấy `LSX_…_001` và `LSX_…_002` theo thứ tự lịch. `001` có nhãn **Theo kế hoạch: tiếp theo**, `002` có nhãn **Chạy trước kế hoạch nếu chọn**. Tối đa 5 LSX, còn lại sau nút **Xem thêm**. |
| 9.2 | Mở `LSX_…_001` → **Ghi nhật ký**. Kiểm tra phiếu mẫu căn cứ, máy, CTĐH, giờ, nguồn đã nhận. | Form điền sẵn. Tốc độ, kéo màng, khối lượng bìa **bắt buộc** nhập (điền sẵn từ ca trước hoặc kế hoạch, sửa nếu khác thực tế). |
| 9.3 | Nhập bìa tốt/NG, chia sản lượng A và B (cùng sản phẩm phải chia rõ), nhập kg còn cuối kỳ theo lô. Chọn **Sau nhật ký này = Tiếp tục / nghỉ trong cùng đợt** → **Lưu nhật ký**. | Lưu thành công. LSX vẫn còn trong danh sách máy. |
| 9.4 | Ghi nhật ký thứ hai cho `001`. Lần này chọn **Kết thúc đợt chạy (rời khỏi máy)** → **Lưu nhật ký**. | Thông báo "LSX rời khỏi máy; chỉ hiện lại khi được sắp lịch chạy tiếp". Tải lại: `LSX_…_001` **biến mất** khỏi danh sách `DH-01`, `LSX_…_002` vẫn còn. |
| 9.5 | Chọn **Nhật ký đã ghi** → tra cứu `DH-01`. | Hai nhật ký của `001` vẫn xem được. |

Chỉ có hai lựa chọn sau nhật ký: **Tiếp tục** và **Kết thúc đợt chạy**. Không còn "Kết thúc LSX" trong màn này; kết thúc hẳn LSX làm ở **Lần chạy / nhật ký ca** (mục 13).

## 10. Chạy LSX đứng sau trước kế hoạch **[MỚI một phần]**

1. Làm mục này **trước bước 9.4** (khi `001` chưa kết thúc đợt). Chọn **LSX `002` (C)** dù `001` đứng đầu danh sách. Mở đợt/kiểm mẫu cho `002`, ghi nhật ký rồi **Kết thúc đợt chạy**.
2. Kết quả cần thấy: ghi được bình thường dù không phải LSX đầu danh sách; `002` rời máy, `001` vẫn còn.
3. **Chưa có** (đã thống nhất, chưa làm): cảnh báo "thực tế chạy C trước A, B" trên màn kế hoạch và nút cập nhật kế hoạch theo thực tế. Hiện chỉ so sánh thủ công ở mục 11.

## 11. Đối chiếu kế hoạch ban đầu và thực tế

Vào **Kế hoạch → Định Hình**.

1. Chọn khoảng ngày chứa ngày test; ngày chốt là ngày đã **Chốt bản đầu ngày** (bước 5.5).
2. Chế độ **So sánh · đầu ngày với thực tế** → **Tải chế độ đã chọn**.
3. Kết quả: mỗi LSX có giờ/máy/sản lượng kế hoạch đầu ngày và thực tế từ nhật ký; LSX chạy lệch giờ hoặc thứ tự hiện độ lệch.
4. Chế độ **So sánh · đầu ngày với cập nhật** dùng để xem khi kế hoạch đã được lưu lại.

## 12. Hiện lại LSX đã rời máy **[MỚI]**

1. **Kế hoạch → Định Hình**: mở lại `LSX_…_001` (nhu cầu còn sản lượng), sửa một thông tin (ví dụ giờ bắt đầu) → **Đưa vào bản nháp → Tính thử → Lưu kế hoạch**.
2. Vào **Nhật ký định hình → DH-01**.
3. Kết quả: `001` hiện lại ở máy chỉ sau khi lưu kế hoạch có tác động đến nó. Lưu kế hoạch chỉ chạm LSX khác thì `001` vẫn không hiện.
4. Nếu `001` hiện lại và đợt trước đã đóng, cần mở đợt/kiểm mẫu mới trước khi ghi nhật ký.

## 13. Kết thúc LSX và đối soát NVL

1. Đảm bảo không còn NVL dư: trả hoặc chuyển phần còn lại (**Phiếu bàn giao**), nhập đủ tiêu hao ở nhật ký cuối.
2. Vào **Lần chạy / nhật ký ca** → mở LSX → **Kết thúc**.
3. Kết quả: kết thúc thành công khi không còn phiếu nháp/chờ nhận, trả chờ kho, giao dịch chưa chốt hoặc số dư theo lô khác 0. Nếu còn thì có thông báo lý do và LSX chưa kết thúc.

## 14. Cắt và ép biên (nếu thử)

1. **Lệnh → nhật ký hút nguồn → Cắt / Ép biên**: chọn nguồn từ nhật ký định hình đã chốt, máy `BC-01`.
2. Kết quả: lượng nguồn còn lại giảm khi ghi cắt; không cho cắt quá lượng tốt còn lại.

## 15. Những điều chưa làm hoặc cần lưu ý

- **Đường sửa nhật ký cho văn phòng**: chưa có. Sau khi LSX rời máy, nhật ký cuối chưa sửa được trên màn nhập; cần màn riêng có quyền (đã thống nhất, chưa làm).
- **Cảnh báo lệch thứ tự và nút cập nhật kế hoạch theo thực tế**: chưa làm.
- Chữ ký cấp/nhận bằng người ký giả không phải xác thực Google thật. Template QC và thư mục lưu có thể là dữ liệu local; chưa kiểm chứng chọn file/thư mục hoặc xuất phiếu Drive thật nếu chưa cấu hình Google.
- Không nhập tốc độ/chạy thuần nếu chưa đo thật khi test; ngoại lệ: tốc độ, kéo màng, khối lượng bìa trong nhật ký hiện là bắt buộc.
- Cột **Đã Giao / Còn Lại** của màn Đơn hàng là lượng giao hàng, không phải lượng đã định hình.

## 16. Bảng ghi chép khi test

| Mục | Giá trị thực tế |
|---|---|
| Số PO A / B / C | |
| Mã CTĐH A / B / C | |
| `PO_NVL`, `DN`, lô `N_NVL` | |
| LSX 001 / 002 | |
| Mã phiếu cấp/bàn giao | |
| Mã phiếu mẫu QC | |
| Lỗi gặp phải (bước, nội dung, ảnh chụp) | |
