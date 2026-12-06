# Spec đã chốt và kế hoạch thực hiện — đợt tiếp theo

Ngày lập: 02/12/2026. Nguồn: [BANG_TEST_CHUC_NANG.md](BANG_TEST_CHUC_NANG.md) và trao đổi sau đó. File này mô tả **điều sẽ làm**; [FlowSanXuat.md](FlowSanXuat.md) tiếp tục mô tả **điều đã làm**, sẽ cập nhật sau khi từng pha xong.

---

## A. Quyết định nghiệp vụ đã chốt

### A1. Ký, giao nhận, bằng chứng
| Mã | Quyết định |
|---|---|
| K1 | **Ký đơn giản:** không cần Google proof, không nhập lại mật khẩu. Máy xưởng dùng chung một tài khoản kỹ thuật; người ký chọn/gõ **tên cá nhân** (A hoặc B) rồi **vẽ nét ký**. Hệ thống lưu: tên người ký, tài khoản đăng nhập, giờ, nét ký, hash nội dung. Áp dụng cho mọi chữ ký (bàn giao NVL, phiếu mẫu, phiếu QC). |
| K2 | "Người cấp ≠ người nhận" kiểm theo **tên người ký**, không theo tài khoản (vì dùng chung tài khoản). |
| K3 | **Mọi khâu giao nhận đều phải có ký và có hồ sơ**; sau khi ký, hồ sơ (PDF) **đẩy lên thư mục Drive chỉ định** (chọn thư mục giống IQC). Khâu cần ký: nhận màng từ NCC (**mới**), cấp kho → máy (có, thêm đẩy Drive), trả nhựa dư máy → kho (thêm ký), chuyển nhựa giữa LSX (thêm ký), nhập kho thành phẩm (mới, xem C). Nếu còn khâu giao nhận nào chưa nằm trong danh sách thì coi là thiếu và bổ sung. |
| K4 | **Quyền ký:** ký cấp cho sản xuất = Kế hoạch, Kho, QC; nhận màng từ NCC = Kế hoạch, Kho, QC; nhận nội bộ để chạy máy = Kỹ thuật máy. Cần mã quyền mới tách các việc này. Hiện một số vai trò đang để full quyền để test; phải rà lại ma trận trước khi dùng thật. |
| K5 | **IQC không chặn cấp.** Lô OK/NG/chưa IQC đều cấp được; người cấp chịu trách nhiệm. Khi cấp lô NG hoặc chưa IQC: cảnh báo + người cấp xác nhận, ghi vào phiếu. |
| K6 | Ảnh cân/nhãn lô: **cho đính, không bắt buộc**. |
| K7 | **Thiếu bằng chứng vẫn cho lưu** (phiếu mẫu, ảnh, kg thực nhận…); gắn cờ "thiếu bằng chứng" và gom vào danh sách "Cần bổ sung". |
| K8 | Lưu thêm hash của PDF cuối cùng (ưu tiên thấp). |
| K9 | Phiếu QC/mẫu: **tiêu chuẩn và phương pháp chỉ xem**, luôn lấy từ template đã duyệt (server bỏ qua giá trị client gửi). |
| K10 | **Template chỉ xem:** ERP khóa file khi duyệt (nếu Drive cho phép). Muốn sửa template thì sửa **trực tiếp trên Drive**, ERP phát hiện file đổi → template tạm ngưng → quản lý đăng ký lại. Phiếu cũ giữ nguyên bản chụp. |
| K11 | **Kg giao = kg nhận (chốt 05/12/2026).** Một phiếu giao nhận hoàn tất chỉ có **một** số lượng hai bên cùng xác nhận; không để tồn tại hai số khác nhau. Nhận **lớn hơn** giao: báo lỗi (đã làm). Nhận **ít hơn** giao: người nhận không được tự ý chốt, phải làm việc với người giao để xác nhận lại số kg; phần chênh lệch hoàn về kho. Chi tiết luồng ở mục **Pha 5b** bên dưới. |

### A2. Nhật ký sản xuất
| Mã | Quyết định |
|---|---|
| N1 | Mã nhật ký hút **`NKH_yymmdd_xx`**, `xx` tăng từ 01–99 theo ngày, **backend tự sinh** (không do giao diện gửi). Mã cũ giữ nguyên. |
| N2 | Trong màn LSX: chọn LSX → danh sách nhật ký của LSX → bấm vào xem chi tiết / sửa. |
| N3 | Thời gian: **setup, nghỉ trưa, nghỉ khác đều nằm trong khoảng bắt đầu – kết thúc**, mỗi loại là một dòng (loại + từ giờ – đến giờ). **Chạy thuần = (kết thúc − bắt đầu) − tổng các dòng đó.** Máy chạy thông trưa thì không có dòng nghỉ. |
| N4 | Trọng lượng bìa tính theo **gram**; mọi số khác làm tròn tối đa **2 chữ số thập phân**. |
| N5 | **Hoàn thiện** việc sửa nhật ký đã chọn "Kết thúc đợt" (đổi lại "Tiếp tục", mở lại đợt) theo phần đang dở trong working tree, có test. |
| N6 | Kết thúc LSX **không bị chặn** vì còn nhựa dư; ngay trong hộp thoại kết thúc chọn **trả kho** hoặc **chuyển sang LSX khác**. Vẫn chặn các điều kiện toàn vẹn dữ liệu (phiếu nháp/chờ nhận, trả chờ kho, giao dịch chưa chốt). |
| N7 | Kết thúc LSX chỉ cần có **ít nhất một bản ghi nhật ký** (đúng như hiện tại); đổi câu báo lỗi cho khỏi hiểu nhầm "chốt ca". |
| N8 | Quy tắc hiện hành giữ nguyên: kế hoạch không đặt giờ bắt đầu trong quá khứ; nhật ký đúng máy và không trùng giờ; nhu cầu theo nhựa thực tế cấp. |

### A3. Kế hoạch
| Mã | Quyết định |
|---|---|
| P1 | Kế hoạch dự kiến **lưu lần đầu trong ngày** là bản gốc; thay đổi sau đó lưu thành **bản thay đổi kèm lý do**. |
| P2 | Màn kế hoạch có nút **"Cập nhật theo thực tế"**, chỉ chạy khi bấm: CTĐH có nhật ký **"Kết thúc"** → cập nhật thời gian theo thực tế; nhật ký **"Tiếp tục"** mà chưa hết thời gian kế hoạch → kế hoạch giữ nguyên. Người lập kế hoạch sau đó lập tiếp. |

### A4. Kho, truy xuất, thành phẩm
| Mã | Quyết định |
|---|---|
| T1 | Màn Tồn kho thêm cột **Đã giữ, Đã cấp, Khả dụng** và nút **Giữ / Cấp** mở lại chức năng giữ/cấp sẵn có (không viết logic thứ hai). |
| T2 | **Lô NVL = ngày sản xuất + quy cách** (+ mã nhập `N_NVL_…`). Không thêm số lô NCC, không cần migration. |
| T3 | **Truy xuất** ngược (LSX / nhật ký / lô TP → lô NVL, NCC, IQC) và xuôi (lô NVL → các LSX, lô TP). |
| T4 | **Thành phẩm tính ở ép biên** nếu sản phẩm có ép biên; nếu không thì ở **cắt**. Cần cờ "có ép biên" theo sản phẩm. |
| T5 | Thông tin tối thiểu trên tem để truy xuất: **mã lô TP**, mã SP / CTĐH, PO, ngày sản xuất, số lượng, máy/ca. Mã lô TP đề xuất `TP_yymmdd_xx` (01–99/ngày), gắn với nhật ký công đoạn cuối. |
| T6 | Menu: thêm `/production/handovers`; gộp màn đặt lịch; ẩn "Bế Dán · Chưa triển khai" cho tới khi làm. |

### A5. Tạm hold (sẽ làm sau khi bạn gửi chi tiết)
- **5.1 "Bố trí nhựa":** nút nằm **bên trong hộp thoại "Lần chạy"** (bấm vào một LSX ở `/production/runs` mới mở), và chỉ dùng được khi LSX **chưa phát** (sau phát cả khối bị khóa, chỉ còn hộp thoại "Bổ sung / điều chỉnh phần giữ"). Có thể chính việc khó thấy này là vấn đề; xem lại khi làm phần gộp nhập kg.
- **Cắt / Ép biên** (nhật ký riêng, cắt xong mới ép biên), **Bế Dán / hộp nhựa**, **NCR/CAPA**, **giao hàng / đóng gói chi tiết**: chỉ viết spec khi bạn gửi chi tiết.

---

## B. Điểm tôi đã giả định, mời bạn xem

1. **Tên người ký (K1):** ô gõ/chọn tên có gợi ý từ những tên đã từng ký, không tạo bảng nhân sự mới (không cần migration). Nếu bạn muốn danh sách nhân sự cố định, đổi sang bảng mới và cần duyệt migration.
=> Tạm không cần tạo mới.
2. **`xx` 01–99 (N1, T5):** reset mỗi ngày; quá 99 trong một ngày thì báo lỗi rõ ràng. Nếu ngày nào cũng gần 99, đổi sang 3 chữ số.
3. **Các khâu ký (K3):** danh sách trên là suy ra từ luồng hiện tại. Bàn giao bán thành phẩm hút → cắt → ép biên chưa có và nằm trong phần hold.
=> Đoạn này thì không cần ký, chỉ là chuyển công đoạn sản xuất thôi.
4. **Lô thành phẩm (T4, T5) phụ thuộc cắt/ép biên:** vì thành phẩm tính ở ép biên/cắt, phần lô TP và nhập kho TP chỉ làm sau khi có spec cắt/ép biên.
5. **Khóa template (K10):** chưa thử với file Drive thật; nếu Drive không cho khóa, ERP vẫn phát hiện thay đổi và tạm ngưng template. Quy tắc "version mới dùng Spreadsheet ID khác" giữ nguyên (tức sửa xong thì copy ra file mới rồi đăng ký lại).

---

## C. Kế hoạch thực hiện theo pha

Quy ước (theo CLAUDE.md): mỗi pha nhỏ, giữ API contract, sửa backend thì build lại container backend, **không tự chạy test** (bạn tự test; tôi chỉ chạy pytest khi bạn yêu cầu), migration và đổi phân quyền **cần bạn duyệt trước**. Kích thước: S nhỏ, M vừa, L lớn.

| Pha | Nội dung | Mã | Cần duyệt | Cỡ |
|---|---|---|---|---|
| 1 | **Nền tảng ký đơn giản**: bỏ Google proof khỏi mọi luồng ký, thêm "tên người ký", kiểm người cấp ≠ người nhận theo tên | K1, K2 | Đổi bảo mật (đã đồng ý nguyên tắc) | M |
| 2 | **QC chỉ xem + template khóa**: server lấy tiêu chuẩn/phương pháp từ bản chụp; UI chỉ đọc; thử khóa file Drive khi duyệt; lưu hash PDF | K9, K10, K8 | Không | M |
| 3 | **Nhật ký (lõi hằng ngày)**: mã `NKH_yymmdd_xx`; danh sách nhật ký theo LSX; dòng setup/nghỉ trong khoảng giờ + chạy thuần; làm tròn, gram; hoàn thiện sửa nhật ký đóng đợt; đổi câu báo lỗi kết thúc | N1–N5, N7, N4 | Không (nếu lưu dòng nghỉ trong JSON hiện có; nếu cần cột mới thì xin duyệt) | L |
| 4 | **Kết thúc LSX khi còn nhựa dư**: chọn trả kho / chuyển LSX khác ngay trong hộp thoại; bỏ chặn số dư | N6 | Không | M |
| 5 | **Giao nhận có ký + hồ sơ Drive**: ký nhận màng từ NCC; phiếu cấp, trả, chuyển có ký; PDF lên thư mục Drive chỉ định; ảnh tùy chọn; kg thực nhận; cảnh báo cấp lô NG/chưa IQC; mã quyền ký mới | K3–K6 | **Migration** (lưu ký nhận màng) + **quyền mới** | L |
| 6 | **Cờ thiếu bằng chứng + "Cần bổ sung"**: nhật ký thiếu phiếu mẫu, ca thiếu nhật ký, giao nhận thiếu ảnh/kg; màn danh sách cho QC/quản lý (tính khi truy vấn, không lưu cờ) | K7 | Không | M |
| 5b | **Xử lý chênh lệch giao – nhận** (làm tiếp sau Pha 5): trạng thái "Chờ xác nhận chênh lệch", người giao ký xác nhận số mới, cập nhật số lượng phiếu, hoàn phần chênh lệch về kho | K11 | **Đổi trạng thái phiếu + giao dịch kho (hoàn kho) + quyền ký xác nhận** | M–L |
| 7 | **Kế hoạch**: bản đầu ngày + bản thay đổi kèm lý do; nút "Cập nhật theo thực tế" | P1, P2 | Không (tái dùng chốt đầu ngày và so sánh sẵn có) | M |
| 8 | **Truy xuất ngược/xuôi** theo lô NVL → LSX → nhật ký hút | T2, T3 | Không | M |
| 9 | **Tồn kho + menu**: cột Đã giữ/Đã cấp/Khả dụng, nút Giữ/Cấp; thêm handovers vào menu; gộp lịch; ẩn Bế Dán | T1, T6 | Không | S–M |
| 10 | **Lô thành phẩm + nhập kho TP + tem** | T4, T5 | Migration | L, **chờ spec cắt/ép biên** |

**Thứ tự đề xuất:** 1 → 2 → 3 → 4 → 6 → 5 → **5b** → 7 → 8 → 9 → 10. (Tình trạng 05/12/2026: pha 1–6 đã làm; 5b là phần còn lại của giao nhận; 7–10 chưa làm.) Lý do: pha 1 là nền cho mọi chữ ký; pha 2 sửa lỗ hổng nghiêm trọng nhất; pha 3–4 là việc hằng ngày của kỹ thuật; pha 5 lớn và cần duyệt migration nên làm sau khi các pha không cần duyệt xong. Bạn có thể đổi thứ tự.

### Cách bạn xác nhận từng pha (test tay, không cần tôi chạy)
| Pha | Kịch bản gợi ý |
|---|---|
| 1 | Đăng nhập tài khoản thường, ký bàn giao với tên "A", người nhận ký "A" → bị chặn; ký "B" → được. |
| 2 | Mở phiếu QC theo template: ô tiêu chuẩn/phương pháp không sửa được; thử gửi API với giá trị khác (tôi cung cấp lệnh) → PDF vẫn đúng bản gốc. |
| 3 | Ghi nhật ký hút → mã `NKH_yymmdd_01`; ghi cái thứ hai → `_02`. Thêm dòng nghỉ trưa 60 phút trong ca 7h–16h → chạy thuần = 8h. Mở LSX → thấy danh sách nhật ký. Sửa nhật ký đã "Kết thúc đợt" thành "Tiếp tục". |
| 4 | LSX còn 20 kg nhựa dư → bấm Kết thúc → chọn trả kho (phiếu trả chờ kho) hoặc chuyển LSX khác. |
| 5 | Nhận màng từ NCC → ký → PDF xuất hiện trong thư mục Drive đã chọn; cấp lô NG → có cảnh báo và người cấp xác nhận. |
| 6 | Ca máy có phân công nhưng không có nhật ký → xuất hiện trong "Cần bổ sung". |
| 5b | Cấp 55 kg, người nhận nhập thực nhận 50 kg → phiếu "Chờ xác nhận chênh lệch", chưa dùng được cho sản xuất; người giao ký xác nhận 50 kg → phiếu đã nhận 50 kg, kho nhận lại 5 kg, số dư LSX đúng; nhập thực nhận 60 kg → báo lỗi. |
| 7 | Nhật ký "Kết thúc" sớm hơn kế hoạch → bấm "Cập nhật theo thực tế" → kế hoạch đổi; nhật ký "Tiếp tục" → kế hoạch giữ nguyên. |
| 8 | Nhập một mã lô NVL → thấy các LSX và nhật ký đã dùng; nhập LSX → thấy lô NVL, NCC, IQC. |

### Pha 5b — Xử lý chênh lệch giao – nhận (đã chốt hướng, chưa làm)

**Vấn đề hiện tại (sau Pha 5):** phiếu bàn giao có hai số: `quantity` (kg giao, đã trừ kho lúc ký cấp, là số kho và nhật ký sản xuất dùng) và `snapshot.actual_received_kg` (kg thực nhận, chỉ là bằng chứng). Hai số được phép lệch; nếu lệch thì sản xuất vẫn tính theo số giao và không ai chịu trách nhiệm phần chênh lệch. Phiếu đã ký cấp không hủy/sửa số lượng được (chỉ hủy được phiếu nháp) nên chưa có cách thống nhất lại số kg. Hiện đã chặn nhận > giao.

**Luồng đề xuất:**
1. Người nhận nhập kg thực nhận khi ký nhận.
2. Bằng kg giao: hoàn tất như hiện nay.
3. Nhỏ hơn kg giao: phiếu sang trạng thái mới **"Chờ xác nhận chênh lệch"** (chưa tính là đã nhận; phần NVL chưa dùng được cho sản xuất, như trạng thái chờ nhận hiện tại).
4. Người giao xem chênh lệch, ký xác nhận số mới (hoặc từ chối để người nhận cân lại).
5. Hai bên thống nhất: cập nhật `quantity` = số đã thống nhất, **phần chênh lệch tự hoàn về kho** (một giao dịch kho kèm truy vết tới phiếu), phiếu sang `received`.
6. Lớn hơn kg giao: báo lỗi (đã làm).

**Việc cần làm khi tới pha:**
- Trạng thái mới và chuyển trạng thái trong `handover_service` (ký nhận, ký xác nhận chênh lệch, từ chối); cập nhật listing, màn hình phiếu và danh sách.
- Giao dịch hoàn kho phần chênh lệch: dùng luồng trả/điều chỉnh sẵn có trong `allocation_service` (`return_limit`, quyền kho, sổ `film_movements`); nguyên tử với việc đổi số lượng phiếu.
- Chữ ký: hai bên ký trên số đã thống nhất (hash nội dung gồm số kg mới); lưu lịch sử chênh lệch (số giao ban đầu, số nhận, ai xác nhận, lúc nào) trong snapshot và audit.
- Quyền: ai được ký xác nhận chênh lệch (người giao: `MATERIAL_HANDOVER_ISSUE`), người duyệt ngoại lệ nếu cần — **cần người dùng duyệt**.
- Phiếu in/PDF hiện số giao ban đầu và số đã thống nhất khi có chênh lệch; "Cần bổ sung" (Pha 6) coi phiếu chờ xác nhận chênh lệch là việc cần xử lý.
- Dữ liệu cũ đã nhận với kg thực nhận ≠ kg giao: quyết định cách đối soát (chỉ cảnh báo hay xử lý hàng loạt).
- Test: nhận bằng/nhỏ hơn/lớn hơn; từ chối; hoàn kho đúng số; tồn kho và số dư LSX sau xử lý.

**Câu hỏi còn mở (cần người dùng quyết định trước khi làm):**
- Phần chênh lệch **hoàn kho** hay **ghi hao hụt**? (đang đề xuất hoàn kho.)
- **Số cuộn:** phiếu bàn giao hiện chỉ có kg; số cuộn chỉ có ở phiếu nhập màng (`film_receipts.rolls`). Có cần thêm số cuộn giao / số cuộn nhận vào phiếu bàn giao và đưa vào kiểm tra chênh lệch không? Nếu có: thêm cột/JSON, kiểm tra cuộn nhận ≤ giao, hiển thị trên phiếu.

### Rủi ro cần biết
- **Bỏ Google proof khỏi chữ ký** làm giảm độ tin cậy danh tính (ai đăng nhập cũng gõ tên được). Bạn đã chấp nhận, có thể siết lại bằng PIN từng người sau này nếu phát sinh sự cố.
- **Pha 5 đụng sổ cấp–trả và tồn kho**: phải giữ transaction và không ghi đôi; sẽ làm cẩn thận, backup trước khi áp dụng migration.
- **Dữ liệu cũ** (12 LSX trước bộ P14) không tự chuyển; mã nhật ký cũ không đổi.
