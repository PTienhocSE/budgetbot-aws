# Bộ Chuẩn Hóa 10 Nhãn Phân Loại Giao Dịch (BudgetBot Taxonomy)

Tài liệu này định nghĩa rõ **mục đích cốt lõi**, **phạm vi áp dụng** và **quy tắc phân tách ranh giới (disambiguation)** cho **10 danh mục chuẩn** trong hệ thống BudgetBot (được đồng bộ giữa Rule Engine, NLP Classifier, RAG Normalizer và bộ dữ liệu huấn luyện).

---

## 1. Bảng Đặc Tả 10 Nhãn Phân Loại

| STT | Nhãn (Key) | Tên Tiếng Việt | Loại dòng tiền | Mục đích & Định nghĩa cốt lõi | Ví dụ tiêu biểu |
| :---: | :--- | :--- | :---: | :--- | :--- |
| 1 | **`Food`** | Ăn uống & Thực phẩm | Chi (`-`) | Toàn bộ chi phí ăn uống trực tiếp (cơm, phở, cà phê, trà sữa, ăn nhậu, đặt đồ ăn) **và** đi chợ/siêu thị mua **thực phẩm tươi sống để nấu ăn** (rau củ, thịt cá). | `Highlands Coffee`, `ăn trưa cơm tấm`, `GrabFood`, `Bách Hóa Xanh mua thịt cá`, `WinMart mua rau củ` |
| 2 | **`Transport`** | Di chuyển & Phương tiện | Chi (`-`) | Chi phí đi lại, nhiên liệu và bảo dưỡng phương tiện cá nhân hoặc công cộng. | `GrabBike`, `Xanh SM`, `đổ xăng Petrolimex`, `gửi xe`, `vé máy bay Vietjet`, `VETC/ePass`, `thay nhớt xe` |
| 3 | **`Shopping`** | Mua sắm & Quà tặng | Chi (`-`) | Chi phí mua hàng hóa vật chất, đồ dùng cá nhân, gia dụng, điện tử, mỹ phẩm, sách vở **và toàn bộ chi phí mua quà / tặng quà / mừng hiếu hỉ**. | `Shopee`, `Lazada`, `Uniqlo`, `Điện Máy Xanh`, `mua hoa tặng quà`, `CK mừng cưới`, `góp tiền sinh nhật`, `lì xì cho cháu` |
| 4 | **`Utilities`** | Hóa đơn & Nhà ở | Chi (`-`) | Chi phí sinh hoạt thiết yếu cố định định kỳ cho nơi ở và hạ tầng viễn thông/tiện ích. | `tiền điện EVN`, `tiền nước Sawaco`, `Internet FPT/VNPT`, `cước Viettel/Mobifone`, `tiền thuê nhà`, `tiền phòng trọ`, `phí quản lý chung cư`, `tiền gas` |
| 5 | **`Entertainment`** | Giải trí & Thể thao | Chi (`-`) | Chi phí vui chơi, giải trí, du lịch, sự kiện, trò chơi **và rèn luyện thể thao**. | `vé xem phim CGV`, `Steam game`, `nạp Valorant`, `concert`, `karaoke`, `du lịch Đà Lạt`, `phòng gym California/Fit24`, `bida/bowling` |
| 6 | **`Health`** | Y tế & Sức khỏe | Chi (`-`) | Chi phí khám chữa bệnh, thuốc men, xét nghiệm, nha khoa, kính thuốc, tiêm chủng và bảo hiểm sức khỏe. | `Nhà thuốc Long Châu`, `Pharmacity`, `bệnh viện Bạch Mai/Chợ Rẫy`, `Medlatec`, `tiêm ngừa VNVC`, `bảo hiểm sức khỏe Bảo Việt` |
| 7 | **`Subscriptions`** | Dịch vụ số định kỳ | Chi (`-`) | Các gói thuê bao phần mềm, nội dung số, lưu trữ đám mây và công cụ AI trả phí theo chu kỳ tháng/năm. | `Netflix`, `Spotify`, `YouTube Premium`, `iCloud`, `Google One`, `ChatGPT Plus`, `Claude Pro`, `Cursor Pro`, `GitHub Copilot`, `Canva Pro` |
| 8 | **`Income`** | Thu nhập | Thu (`+`) | Mọi dòng tiền **đi vào** từ bên ngoài làm tăng tài sản hoặc tiền nhận vào túi: lương, thưởng, freelance, lãi tiết kiệm, cổ tức, hoàn tiền (refund), bán đồ cũ, **nhận lì xì / được cho tặng tiền**, **người khác trả nợ cho mình (thu nợ)**, **CK dương từ người khác**. | `Lương tháng 05`, `thưởng KPI`, `hoàn tiền Shopee`, `lãi tiết kiệm`, `nhận lì xì đầu năm`, `được cho tiền`, `mẹ cho 500k`, `Minh trả nợ 300k`, `CK từ Nguyễn Văn A` |
| 9 | **`Transfer`** | Chuyển khoản & Điều chuyển | Hai chiều (`-` / `+`) | Chuyển tiền giữa các tài khoản/ví của bản thân (`nạp/rút ví`, `tiết kiệm`), **đi vay mượn (`+`)**, hoặc chuyển khoản P2P không gắn mục đích tiêu dùng cụ thể (**mình đi trả nợ**, cho vay, tạm ứng, CK cho người khác `-`). | `CK đến Nguyễn Văn A`, `CK cho Nam`, `nạp ví MoMo`, `rút ví ZaloPay (+)`, `chuyển tiền tiết kiệm`, `vay Nghĩa 500k (+)`, `trả nợ bạn (-)`, `cho vay tạm ứng (-)` |
| 10 | **`Other`** | Khác / Chưa rõ | Chi (`-`) / Không xác định | Phí ngân hàng, rút tiền mặt ATM, quyên góp từ thiện, hoặc giao dịch chỉ có mã ngân hàng mờ không đủ ngữ nghĩa phân loại. | `Phí SMS Banking`, `phí duy trì thẻ`, `rút tiền ATM`, `quyên góp từ thiện`, `FT2601029484910`, `TRX998123` |

---

## 2. Nguyên Tắc Phân Tách Ranh Giới Quan Trọng (Disambiguation Rules)

1. **Tặng quà / Cho tiền / Vay & Trả nợ / CK (`Shopping` vs `Transfer` vs `Income`):**
   - **Chi tiền tặng quà** (mua hoa, mua quà, tặng quà sinh nhật, chuyển khoản mừng cưới, góp tiền sinh nhật, lì xì cho người khác) $\rightarrow$ **`Shopping`** (`-`).
   - **Được cho / tặng tiền** (được cho tiền, mẹ cho, bố cho, được tặng, nhận lì xì, số tiền dương `+`) $\rightarrow$ **`Income`** (`+`).
   - **Người khác trả nợ cho mình** (được trả nợ, thu nợ, `[tên người] trả nợ`) $\rightarrow$ **`Income`** (`+`).
   - **CK dương từ bên ngoài** (sao kê ghi có `+` từ người khác, `"CK từ [tên]"`, `"+500k ck"`) $\rightarrow$ **`Income`** (`+`).
   - **Đi vay / mượn tiền từ người khác** (`"vay Nghĩa 500k"`, `"mượn bạn 1tr"`) hoặc **rút ví / chuyển khoản nội bộ của chính mình** $\rightarrow$ **`Transfer`** (`+`).
   - **Mình đi trả nợ / cho vay / CK cho người khác** (trả nợ bạn, trả nợ thẻ, cho vay, tạm ứng, CK cho Nam) $\rightarrow$ **`Transfer`** (`-`).
   - **Câu nhập nhanh mơ hồ chiều dòng tiền** (ví dụ chỉ ghi `"trả nợ 500k"`, `"cho 200k"`, `"ck 500k"` không kèm dấu `+/-` hoặc chủ thể) $\rightarrow$ Hệ thống hỏi lại người dùng chọn **Thu nhập (`+`)** hoặc **Chi tiêu / Chuyển khoản (`-`)** trước khi lưu.
2. **Nhà ở & Phòng trọ (`Utilities` vs `Transfer`):**
   - Dù thanh toán bằng chuyển khoản ngân hàng, giao dịch ghi rõ **`tiền thuê nhà`**, **`phòng trọ`**, **`tiền phòng`**, **`phí chung cư`** $\rightarrow$ **`Utilities`** (không rơi vào `Transfer`).
3. **Siêu thị (`Food` vs `Shopping`):**
   - Ghi rõ mua **thực phẩm tươi sống / nấu ăn** (`Bách Hóa Xanh`, `thực phẩm`, `rau củ`, `thịt cá`, `đi chợ`) $\rightarrow$ **`Food`**.
   - Mua sắm **đồ dùng, quần áo, mỹ phẩm, điện máy** hoặc đơn siêu thị tổng hợp (`Shopee`, `Uniqlo`, `Aeon Mall`, `Co.opmart`) $\rightarrow$ **`Shopping`**.
4. **Chuyển khoản có mục đích tiêu dùng vs chuyển khoản thuần (`Intent-first`):**
   - Hệ thống **luôn ưu tiên mục đích tiêu dùng** trước từ khóa `"chuyển khoản"` / `"CK"`:
     - `"CK tiền ăn xôi"` $\rightarrow$ **`Food`**
     - `"CK tiền điện"` / `"CK tiền phòng trọ"` $\rightarrow$ **`Utilities`**
     - `"CK mừng cưới"` / `"CK mua hoa tặng quà"` $\rightarrow$ **`Shopping`**
     - `"CK đến Nguyễn Văn A"` (không rõ mục đích) hoặc `"CK trả nợ"` $\rightarrow$ **`Transfer`**
5. **Dịch vụ số (`Subscriptions`) vs Viễn thông (`Utilities`) vs Giải trí (`Entertainment`):**
   - Cước mạng Internet/Di động (`FPT`, `VNPT`, `Viettel`, `Mobifone`) $\rightarrow$ **`Utilities`**.
   - Gói thuê bao phần mềm/nội dung số (`Netflix`, `Spotify`, `ChatGPT`, `iCloud`) $\rightarrow$ **`Subscriptions`**.
   - Vé xem phim rạp (`CGV`), nạp game (`Steam`, `Valorant`), du lịch, karaoke, phòng tập `Gym` $\rightarrow$ **`Entertainment`**.
6. **Cơ chế học cá nhân hóa (`user_category_overrides`):**
   - Khi người dùng chỉnh sửa hoặc xác nhận lại một giao dịch có độ tin cậy thấp (`low`/`medium`), quy tắc cá nhân hóa được lưu theo `(user_id, normalized_desc)` để các giao dịch tương tự sau đó ưu tiên khớp theo lựa chọn riêng của người dùng (`engine = user_memory`, `confidence = high`).
