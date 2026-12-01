# BudgetBot (`pfm_rag`) — Tài Liệu Hệ Thống Toàn Diện

> **Đối tượng độc giả:** Bất kỳ ai muốn hiểu **cách hệ thống BudgetBot vận hành từ gốc đến ngọn**. Phần 1 giải thích các khái niệm AI, Embedding và RAG bằng ví dụ đời thường (không cần nền tảng lập trình hay AI). Phần 2 mô tả từng bước chuyện gì xảy ra khi bạn nạp sao kê và đặt câu hỏi. Phần 3 được trình bày như một bài thuyết trình chuyên sâu về toàn bộ **15 Tài liệu Quyết định Kiến trúc (ADR)** — nêu rõ bài toán thực tế, vì sao cách làm thông thường thất bại, lý do chọn giải pháp hiện tại và các điểm cải tiến vượt trội. Phần 4 là tài liệu kỹ thuật phục vụ tích hợp vào ứng dụng thực tế.

---

## Mục Lục

1. [Phần 1 — Kiến Thức Nền Tảng (Không Cần Biết AI/RAG)](#phần-1--kiến-thức-nền-tảng-không-cần-biết-airag)
2. [Phần 2 — Cách BudgetBot Hoạt Động Từng Bước](#phần-2--cách-budgetbot-hoạt-động-từng-bước)
3. [Phần 3 — Thuyết Trình Chuyên Sâu: 15 ADR (Vấn đề, Giải pháp & Cải tiến)](#phần-3--thuyết-trình-chuyên-sâu-15-adr-vấn-đề-giải-pháp--cải-tiến)
4. [Phần 4 — Tài Liệu Kỹ Thuật & Hướng Dẫn Tích Hợp](#phần-4--tài-liệu-kỹ-thuật--hướng-dẫn-tích-hợp)

---

## Phần 1 — Kiến Thức Nền Tảng (Không Cần Biết AI/RAG)

### 1.1 BudgetBot giải quyết bài toán gì?
Phần lớn ứng dụng quản lý chi tiêu chỉ hiển thị biểu đồ tròn và danh sách giao dịch tĩnh. Khi bạn muốn hỏi một câu thực tế — ví dụ *"Tháng này tôi tiêu ăn uống nhiều hơn tháng trước bao nhiêu, và vì sao?"* — bạn thường phải tự lọc ngày, xuất Excel rồi bấm máy tính.

**BudgetBot (`pfm_rag`)** là một module thông minh dạng "cắm là chạy" (*plug-and-play*), cho phép người dùng hỏi đáp bằng tiếng Việt tự nhiên về chi tiêu của mình và nhận lại:
1. Câu trả lời tiếng Việt rõ ràng, mạch lạc.
2. **Số liệu tính toán chính xác 100%** (tổng chi, trung bình, chênh lệch phần trăm).
3. **Các giao dịch gốc làm bằng chứng đối soát** (các giao dịch khớp gần nhất, tối đa 10 dòng mỗi câu trả lời, cộng thêm các khoản bất thường được gắn cờ), trong khi số lượng và tổng tiền của *toàn bộ* giao dịch khớp được tính trực tiếp bằng SQL — giúp người dùng tự kiểm chứng thay vì phải tin mù quáng vào AI.

---

### 1.2 AI & LLM trong 60 giây (Và vì sao AI rất kém làm toán)
**Mô hình Ngôn ngữ Lớn (LLM)** — ví dụ `gpt-4o-mini` của OpenAI — là phần mềm được huấn luyện trên hàng tỷ trang văn bản để dự đoán từ hợp lý tiếp theo trong câu.

* **Điểm mạnh của LLM:** Hiểu cách nói chuyện đời thường lộn xộn (*"cf"*, *"tiền trọ"*, *"tháng rồi"*), biết tóm tắt xu hướng và viết câu trả lời tự nhiên.
* **Điểm yếu chí mạng của LLM:**
  * **Tính toán số học kém:** Bên trong LLM không có máy tính bỏ túi; nó *ước lượng* con số theo xác suất ngôn ngữ. Đưa cho nó 500 giao dịch và bảo cộng tổng, nó rất dễ tính sai lệch hàng trăm nghìn đồng.
  * **Không biết dữ liệu riêng tư của bạn:** Tự thân LLM chưa từng thấy sao kê ngân hàng của bạn.
  * **Ảo giác (Hallucination):** Khi không chắc chắn, LLM có xu hướng tự bịa ra một con số nghe rất hợp lý — điều tối kỵ trong tài chính cá nhân.

---

### 1.3 Embedding & Vector Database là gì?
Máy tính thông thường tìm kiếm theo **từ khóa chính xác**: tìm chữ `"Ăn uống"` sẽ không khớp với `"Bún bò Huế"` hay `"Cơm tấm"`.

**Mô hình Embedding** giải quyết việc này bằng cách biến mỗi câu chữ thành một dãy số (gọi là **vector**, ví dụ 1.536 con số với mô hình `text-embedding-3-small` của OpenAI) đại diện cho **ý nghĩa**. Các câu cùng nghĩa sẽ nằm gần nhau trên một "bản đồ toán học":

* `"Ăn trưa cơm văn phòng"` và `"Nhà hàng Hải sản"` nằm sát khu vực `"Chi tiêu ăn uống"`.
* `"Đổ xăng Petrolimex"` và `"Grab đi làm"` nằm sát khu vực `"Di chuyển"`.

**Vector Database** (BudgetBot sử dụng **ChromaDB**) lưu trữ các vector ý nghĩa này để tìm nhanh những bản tóm tắt liên quan nhất tới câu hỏi, kể cả khi người dùng dùng từ ngữ khác với dữ liệu gốc.

---

### 1.4 RAG (Retrieval-Augmented Generation) là gì?
Hỏi trực tiếp một LLM giống như bắt nó **thi đóng sách**: chỉ được dùng trí nhớ sẵn có.

**RAG (Tạo sinh Tăng cường Truy xuất)** biến bài thi thành **thi mở sách**:
1. **Retrieve (Truy xuất):** Tìm dữ liệu thật trong kho lưu trữ của người dùng trước.
2. **Augment (Bổ sung ngữ cảnh):** Dán các số liệu và bản tóm tắt tìm được vào đề bài gửi cho LLM.
3. **Generate (Sinh câu trả lời):** Yêu cầu LLM: *"Chỉ được trả lời dựa trên các thông tin xác thực đính kèm dưới đây."*

---

### 1.5 Vì sao RAG truyền thống thất bại với dữ liệu chi tiêu?
Các bài hướng dẫn RAG thông thường (như các notebook trong `RAG-crash-course/notebooks/`) được thiết kế cho văn bản dài như sổ tay nhân sự hay file PDF. Chúng cắt nhỏ văn bản theo số ký tự cố định (ví dụ mỗi đoạn 500 ký tự) rồi lấy ra 3–5 đoạn giống câu hỏi nhất.

Hãy tưởng tượng cách làm đó giống như **cho sao kê ngân hàng vào máy hủy giấy rồi chỉ nhặt 4 mẩu giấy ngẫu nhiên đưa cho AI**:
* **Sai toán hoàn toàn:** AI chỉ nhìn thấy 4 mẩu giấy trong hàng trăm giao dịch nên không thể tính tổng cả tháng.
* **Lẫn lộn thời gian (Temporal leakage):** Hỏi *"tháng trước"* có thể bốc nhầm hóa đơn của 3 tháng trước chỉ vì nội dung giống nhau.
* **Không có bằng chứng kiểm chứng:** Khi AI đọc ra một con số, người dùng không biết số đó cộng từ những giao dịch nào.

BudgetBot giải quyết triệt để bằng cách kết hợp **truy vấn toán học SQL truyền thống** (không bao giờ tính sai) với **các bản tóm tắt tổng hợp theo tháng/danh mục** (để AI luôn nắm được bức tranh toàn cảnh).

---

## Phần 2 — Cách BudgetBot Hoạt Động Từng Bước

BudgetBot có 2 luồng xử lý chính: **lưu trữ & lập chỉ mục giao dịch** khi có dữ liệu mới, và **trả lời câu hỏi** khi người dùng trò chuyện.

### 2.1 Luồng A: Lưu trữ & Lập chỉ mục giao dịch

```mermaid
flowchart LR
    A["File CSV Ngân hàng hoặc App"] -->|"BankCSVImporter / SyncRequest"| B["Danh sách Transaction chuẩn hóa"]
    B -->|"1. Lưu bản ghi gốc"| C["Cơ sở dữ liệu SQL\n(SQLite hoặc PostgreSQL)"]
    B -->|"2. Xác định tháng & danh mục thay đổi"| D["AggregationEngine"]
    D -->|"3. Tạo bản tóm tắt Tổng quan tháng\n& Tóm tắt từng Danh mục"| E["Mô hình Embedding\n(OpenAI hoặc Local Tiếng Việt)"]
    E -->|"4. Lưu vector gắn khóa user_id"| F["ChromaDB Vector Store"]
```

1. **Chuẩn hóa dữ liệu:** File sao kê ngân hàng (Vietcombank, Techcombank, MB Bank...) hoặc dữ liệu từ app được chuyển thành cấu trúc chuẩn thống nhất (`Transaction` gồm `id`, `user_id`, `date`, `amount`, `category`, `description`, `wallet_type`, `is_income`, `metadata`).
2. **Lưu vào SQL:** Toàn bộ giao dịch gốc được lưu vào CSDL quan hệ (SQLite mặc định hoặc PostgreSQL cho production), tách biệt chặt chẽ theo khóa chính `(user_id, id)`.
3. **Tổng hợp sẵn (Pre-aggregation):** Thay vì nhúng từng giao dịch rời rạc, `AggregationEngine` gom nhóm theo từng **tháng** (`YYYY-MM`) và tạo:
   * **1 Overview Chunk (Tổng quan tháng):** Tổng thu, tổng chi, tiết kiệm ròng, tỷ lệ tiết kiệm % và cơ cấu từng danh mục.
   * **N Category Chunks (Theo danh mục):** Mỗi danh mục chi tiêu có một bản tóm tắt kèm số lượng giao dịch, tổng tiền, trung bình, lớn nhất, nhỏ nhất và 3 khoản chi tiêu biểu.
4. **Tạo vector có chọn lọc:** Chỉ các tháng và danh mục bị ảnh hưởng mới được mã hóa vector và cập nhật vào ChromaDB kèm nhãn `user_id`.

---

### 2.2 Luồng B: Xử lý câu hỏi của người dùng

```mermaid
flowchart TD
    Q["Câu hỏi người dùng:\n'Tháng trước tôi chi ăn uống bao nhiêu?'"] --> N["1. VietnameseNormalizer\n• Thời gian -> 2026-10-01 .. 2026-10-31\n• Từ lóng 'ăn uống' -> 'Ăn uống'\n• Ý định -> metric_lookup"]
    N --> SQL["2A. Nhánh SQL Tất định\nTính chính xác SUM, AVG, COUNT, MIN, MAX\n(lọc theo user_id + ngày + danh mục)"]
    N --> VEC["2B. Nhánh Vector Ngữ nghĩa\nTruy vấn Top-K tóm tắt từ ChromaDB\n(khóa cứng theo user_id)"]
    SQL --> CTX["3. Ghép Ngữ cảnh (Prompt Context)\nSố liệu xác thực + Tóm tắt tháng + Giao dịch gốc"]
    VEC --> CTX
    CTX --> LLM["4. LLM Sinh câu trả lời\nDiễn đạt tự nhiên bằng tiếng Việt"]
    LLM --> GATE{"5. Cổng Kiểm định Trung thực\nMọi con số trong nháp có khớp SQL/Bằng chứng?"}
    GATE -->|"Đạt"| OUT["6. Trả về BudgetResponse\n(câu trả lời + metrics + evidence_transactions + điểm số)"]
    GATE -->|"Bản nháp 1 không đạt (tự sửa 1 lần)"| LLM
    GATE -->|"Bản nháp 2 vẫn sai"| FB["Thay thế nháp bằng bản tóm tắt\nSQL chính xác 100% + bảng giao dịch"] --> OUT
```

#### Ví dụ minh họa thực tế
Giả sử hôm nay là **23/11/2026**, người dùng hỏi:
> *"Tháng trước tôi đi cf và ăn uống hết bao nhiêu?"*

1. **Chuẩn hóa (`VietnameseNormalizer`):**
   * `"tháng trước"` → `2026-10-01 00:00:00` đến `2026-10-31 23:59:59.999999` (`period_key="2026-10"`).
   * `"cf"` và `"ăn uống"` → đều được ánh xạ về danh mục chuẩn `["Ăn uống"]`.
   * `"bao nhiêu"` → `intent = "metric_lookup"`.
2. **Truy xuất 2 nhánh song song:**
   * **Nhánh SQL** tính trực tiếp trên bảng `transactions` (lọc theo `user_id`, tháng 10/2026, danh mục `"Ăn uống"`), ra số liệu chính xác tuyệt đối: ví dụ `total_expense = 1.230.000`, `transaction_count = 5`, `average_expense = 246.000`.
   * **Nhánh Vector** tìm trong ChromaDB (lọc cứng theo `user_id` và `category="Ăn uống"`) để lấy 4 bản tóm tắt tương đồng nhất làm ngữ cảnh diễn giải. Vì đã có bộ lọc danh mục nên nhánh này không lọc thêm theo kỳ, do đó có thể lấy cả tóm tắt `"Ăn uống"` của tháng khác. Điều này không thể làm sai số liệu trong câu trả lời: ở bước 4, chỉ `metrics` từ SQL và `evidence_transactions` mới được coi là sự thật đã xác thực.
   * **Nhánh Bằng chứng** lấy 10 giao dịch khớp gần nhất từ SQL để gắn vào `evidence_transactions` (tổng số giao dịch — ở đây là 5 — luôn nằm trong `metrics["transaction_count"]`).
3. **LLM diễn đạt:** LLM nhận sẵn toàn bộ số liệu đã tính toán và viết câu trả lời tiếng Việt tự nhiên — không tự cộng trừ bất kỳ số nào.
4. **Cổng kiểm định (`FaithfulnessVerifier`):** Trước khi trả kết quả về cho app, bộ kiểm toán tự động tách mọi con số tiền tệ và phần trăm trong bản nháp của LLM để đối chiếu với `metrics` và `evidence_transactions`. Nếu LLM lỡ viết nhầm số (ví dụ viết `1.500.000` thay vì `1.230.000`), hệ thống bắt lỗi và yêu cầu viết lại 1 lần kèm con số sai cụ thể; nếu bản nháp thứ 2 vẫn sai, hệ thống **thay thế hoàn toàn** bản nháp bằng bản tóm tắt SQL chính xác 100%.

---

## Phần 3 — Thuyết Trình Chuyên Sâu: 15 ADR (Vấn đề, Giải pháp & Cải tiến)

Mỗi quyết định kiến trúc trong BudgetBot được ghi nhận thành một **ADR (Architecture Decision Record)** tại [`docs/adr/`](./adr). Phần này trình bày từng ADR theo bố cục một bài thuyết trình bảo vệ đề tài: **vấn đề đặt ra là gì**, **vì sao cách làm thông thường thất bại**, **chúng ta thiết kế giải pháp cụ thể ra sao**, và **giá trị cải tiến đạt được**.

---

### ADR 0001 — Chiến lược Aggregated Chunking có cấu trúc
> *Tài liệu: [0001-structured-aggregated-chunking.md](./adr/0001-structured-aggregated-chunking.md) | Mã nguồn: [aggregator.py](../../pfm_rag/aggregator.py)*

* **Vấn đề đặt ra:** Dữ liệu chi tiêu cá nhân không phải là văn bản dài như sách hay quy chế công ty, mà gồm hàng trăm đến hàng nghìn dòng bảng ghi rời rạc (`ngày`, `số tiền`, `danh mục`, `mô tả`). Khi người dùng hỏi *"Tháng 5 tôi tiêu ăn uống ra sao?"*, AI cần nhìn thấy bức tranh tổng thể của cả tháng đó.
* **Cách làm thông thường & Vì sao thất bại:** Các hệ thống RAG phổ biến dùng bộ cắt ký tự (`RecursiveCharacterTextSplitter`) hoặc nhúng từng giao dịch đơn lẻ thành một vector riêng. Khi người dùng hỏi, tìm kiếm vector chỉ trả về 3–5 dòng giống câu hỏi nhất. Hậu quả là: (1) AI chỉ thấy vài hóa đơn lẻ tẻ nên không thể biết tổng chi cả tháng, và (2) 1.000 giao dịch sinh ra 1.000+ vector gây phình to CSDL và tốn kém chi phí embedding.
* **Lý do chọn giải pháp hiện tại:** Thay vì nhúng từng giao dịch thô vào ChromaDB, `AggregationEngine` gom dữ liệu theo từng tháng và **chỉ** lập chỉ mục 2 loại chunk tổng hợp giàu ngữ nghĩa:
  1. **Monthly Category Chunk** (`user_id:YYYY-MM:<category_slug>`, trong đó slug là tên danh mục viết thường, khoảng trắng thay bằng `_`, ví dụ `u1:2026-05:ăn_uống`): Chứa sẵn `transaction_count`, `total_amount`, `average_amount`, `max_amount`, `min_amount` và top 3 giao dịch nổi bật bằng tiếng Việt tự nhiên.
  2. **Monthly Overview Chunk** (`user_id:YYYY-MM:overview`): Tổng hợp `total_income`, `total_expense`, `net_savings`, `savings_rate_pct` và cơ cấu phần trăm từng danh mục.
* **Điểm cải tiến vượt trội:** Kích thước index tăng theo *số tháng × số danh mục có chi tiêu*, không theo số giao dịch: mỗi tháng tạo tối đa 1 overview chunk + 1 chunk cho mỗi danh mục chi tiêu (≤ 9 chunk/tháng với 8 danh mục chuẩn). Bộ dữ liệu mẫu 52 giao dịch trong 3 tháng (`examples/sample_transactions_2026.csv`) tạo ra 25 chunk; 500 giao dịch trong cùng 3 tháng vẫn chỉ tạo ≤ 27 chunk. Mọi chunk truy xuất đều chứa số liệu tổng hợp được tính sẵn của cả tháng.

| Khía cạnh | Cách làm thông thường | Cách triển khai của BudgetBot |
| :--- | :--- | :--- |
| **Đơn vị lập chỉ mục** | Từng dòng giao dịch thô hoặc cắt đoạn ký tự | Tiền tổng hợp thành Monthly Overview + Monthly Category chunk |
| **Kích thước Vector DB** | Tăng tuyến tính theo từng giao dịch ($O(N)$) | ≤ 1 + (số danh mục chi tiêu) chunk mỗi tháng, không phụ thuộc số giao dịch (25 chunk cho bộ mẫu 3 tháng) |
| **Độ đầy đủ ngữ cảnh** | AI chỉ thấy 3–5 mẩu tin rời rạc | Mỗi chunk đều chứa bức tranh số liệu toàn tháng |

---

### ADR 0002 — Kiến trúc Lai 2 Nhánh (Deterministic SQL + Semantic RAG)
> *Tài liệu: [0002-dual-path-deterministic-and-semantic-hybrid.md](./adr/0002-dual-path-deterministic-and-semantic-hybrid.md) | Mã nguồn: [engine.py](../../pfm_rag/engine.py), [db.py](../../pfm_rag/adapters/db.py)*

* **Vấn đề đặt ra:** Một câu hỏi tài chính vừa đòi hỏi **tính toán chính xác tuyệt đối** (*"Tổng tiền ăn là bao nhiêu?"*), vừa cần **khả năng hiểu ngữ cảnh đời thường** (*"Vì sao tháng này tôi chi nhiều hơn và gồm những khoản gì đáng chú ý?"*).
* **Cách làm thông thường & Vì sao thất bại:**
  * *Nếu chỉ dùng Vector RAG:* Giao việc cộng trừ cho LLM trong prompt, dẫn đến sai số học và bịa đặt số liệu.
  * *Nếu chỉ dùng Text-to-SQL:* Dùng LLM sinh câu lệnh SQL trực tiếp; cách này rất dễ lỗi cú pháp khi gặp tiếng Việt lóng, câu hỏi mở, hoặc đòi hỏi tư vấn ngân sách.
* **Lý do chọn giải pháp hiện tại:** `BudgetRAGEngine` tách thành **2 nhánh chạy song song**: Nhánh A gọi trực tiếp SQL tất định (`SUM`, `AVG`, `MIN`, `MAX`, `COUNT`) qua `DatabaseAdapter.compute_period_metrics` để lấy số liệu đúng 100%; Nhánh B truy vấn `ChromaVectorAdapter` để lấy tóm tắt ngữ cảnh. Hai nguồn này được ghép vào prompt để LLM chỉ làm nhiệm vụ *diễn đạt và phân tích*, tuyệt đối không tự tính toán.
* **Điểm cải tiến vượt trội:** Đạt độ chính xác toán học **100%** của cơ sở dữ liệu quan hệ mà vẫn giữ được sự linh hoạt, tự nhiên của trợ lý hội thoại AI.

| Khía cạnh | Cách làm thông thường | Cách triển khai của BudgetBot |
| :--- | :--- | :--- |
| **Bên thực hiện tính toán** | LLM tự cộng trừ dựa trên văn bản | SQL tất định (`SUM`, `AVG`, `MIN`, `MAX`, `COUNT`) |
| **Khả năng hội thoại** | Text-to-SQL trả về bảng cứng nhắc, dễ lỗi | Kết hợp số liệu SQL + ngữ nghĩa ChromaDB + diễn giải LLM |

---

### ADR 0003 — Trả về Gói Bằng Chứng Cấp Giao Dịch (Evidence Payload)
> *Tài liệu: [0003-transaction-level-evidence-payload.md](./adr/0003-transaction-level-evidence-payload.md) | Mã nguồn: [schema.py](../../pfm_rag/schema.py)*

* **Vấn đề đặt ra:** Nhiều ứng dụng tài chính thương mại trả lời kiểu *"Bạn đã chi 4.250.000 VNĐ cho ăn uống"*, nhưng người dùng không thể biết con số đó cộng từ những giao dịch nào, có bị tính nhầm giao dịch chuyển khoản hay không — từ đó mất niềm tin vào AI.
* **Cách làm thông thường & Vì sao thất bại:** Chatbot thông thường chỉ trả về một chuỗi văn bản thuần (`str`). Người dùng muốn kiểm chứng phải thoát màn hình chat, tự mở danh sách giao dịch và lọc lại bằng tay.
* **Lý do chọn giải pháp hiện tại:** Schema `BudgetResponse` trong `schema.py` bắt buộc trả về dữ liệu có cấu trúc gồm `answer` (câu trả lời tự nhiên), `evidence_transactions` (danh sách bản ghi `Transaction` gốc kèm ID, ngày, số tiền, danh mục, mô tả — gồm 10 giao dịch khớp gần nhất với câu hỏi một kỳ, `max(3, ⌊10/N⌋)` giao dịch mỗi kỳ khi so sánh N kỳ, cộng tối đa 3 khoản bất thường), `metrics` (trong đó `transaction_count` và các tổng luôn tính trên *toàn bộ* giao dịch khớp), `verification_status`, `faithfulness_score` và `execution_trace`.
* **Điểm cải tiến vượt trội:** Ứng dụng Frontend (React, React Native) có thể hiển thị ngay bảng đối soát hoặc thẻ giao dịch đính kèm bên dưới bong bóng chat, giải quyết triệt để bài toán minh bạch số liệu.

| Khía cạnh | Cách làm thông thường | Cách triển khai của BudgetBot |
| :--- | :--- | :--- |
| **Định dạng phản hồi** | Chuỗi văn bản đơn thuần | Model `BudgetResponse` có cấu trúc kèm `evidence_transactions` |
| **Khả năng kiểm chứng** | Người dùng phải tự tìm lại giao dịch | Giao dịch gốc tiêu biểu được đính kèm trong mỗi câu trả lời; số lượng/tổng chính xác của toàn bộ giao dịch nằm trong `metrics` |

---

### ADR 0004 — Tái lập chỉ mục Gia tăng theo Sự kiện (Incremental Re-indexing)
> *Tài liệu: [0004-incremental-event-driven-reindexing.md](./adr/0004-incremental-event-driven-reindexing.md) | Mã nguồn: [engine.py](../../pfm_rag/engine.py)*

* **Vấn đề đặt ra:** Trong app quản lý chi tiêu thực tế, người dùng thêm, sửa hoặc xóa giao dịch mỗi ngày. Vì Vector DB lưu các bản tóm tắt theo tháng/danh mục, chỉ cần một giao dịch thay đổi là bản tóm tắt tương ứng phải được cập nhật ngay.
* **Cách làm thông thường & Vì sao thất bại:** Nhiều hệ thống chọn giải pháp đơn giản là xóa sạch và tạo lại embedding cho toàn bộ lịch sử mỗi lần đồng bộ. Với người dùng có dữ liệu 2–3 năm, chỉ thêm 1 ly cà phê mà phải re-embed hàng chục tháng cũ sẽ gây tốn chi phí API, trễ phản hồi nhiều giây, và thường bỏ sót việc xóa chunk cũ khi danh mục trống.
* **Lý do chọn giải pháp hiện tại:** Các hàm `sync_transactions`, `handle_category_correction` và `delete_transaction` chỉ ghi nhận chính xác những cặp `(period, category)` bị ảnh hưởng rồi gọi `_reindex_period(..., touched_categories=...)`. Nhờ cơ chế khóa định danh tổng hợp (`user_id:YYYY-MM:category` và `user_id:YYYY-MM:overview`), hệ thống truy vấn lại SQL và chỉ re-embed **duy nhất** Overview Chunk của tháng đó cùng các Category Chunk bị tác động; nếu danh mục hoặc tháng đó không còn giao dịch nào, hệ thống chủ động gọi `vector_store.delete_chunk(...)` để xóa vector rác.
* **Điểm cải tiến vượt trội:** Mỗi tháng bị ảnh hưởng chỉ tốn 1 lần đọc SQL của tháng đó và 1 lời gọi embedding theo lô (overview + các danh mục bị chạm tới), nên chi phí embedding cho mỗi thay đổi bị chặn trên và không phụ thuộc vào độ dài lịch sử. Chunk rỗng bị xóa nên không còn dữ liệu cũ, và việc tái lập chỉ mục chạy đồng bộ ngay trong lời gọi thay đổi, nên lần `ask()` kế tiếp đã thấy dữ liệu mới.

| Khía cạnh | Cách làm thông thường | Cách triển khai của BudgetBot |
| :--- | :--- | :--- |
| **Chi phí khi có 1 thay đổi** | Re-embed lại toàn bộ lịch sử ($O(\text{tất cả các tháng})$) | Chỉ tính lại & re-embed Overview + các Category bị chạm tới ($O(1)$ cho mỗi tháng bị ảnh hưởng) |
| **Khi xóa hết giao dịch** | Dễ để lại vector mồ côi trong ChromaDB | Tự động xóa chunk rỗng khỏi Vector DB |

---

### ADR 0005 — Bộ Chuẩn hóa Thời gian & Danh mục Tiếng Việt
> *Tài liệu: [0005-vietnamese-temporal-and-category-normalizer.md](./adr/0005-vietnamese-temporal-and-category-normalizer.md) | Mã nguồn: [normalizer.py](../../pfm_rag/normalizer.py)*

* **Vấn đề đặt ra:** Người dùng Việt Nam không hỏi kiểu *"Lọc period=2026-10 và category='Ăn uống'"*. Họ hỏi tự nhiên: *"Tháng trước đi cf hết bao nhiêu?"*, *"Xu hướng 3 tháng gần nhất"*, hay *"Quý 2/2026 tiền trọ hết mấy triệu?"*.
* **Cách làm thông thường & Vì sao thất bại:** Nếu đẩy thẳng cụm *"tháng trước"* vào tìm kiếm vector, mô hình không hiểu đó là mốc lịch cụ thể nào — dẫn đến **rò rỉ thời gian (temporal leakage)**, bốc nhầm hóa đơn của tháng khác chỉ vì câu chữ tương tự. Tương tự, các từ lóng như `"cf"`, `"trà sữa"`, `"đổ xăng"` thường không khớp trực tiếp với tên danh mục chuẩn trong CSDL.
* **Lý do chọn giải pháp hiện tại:** `VietnameseNormalizer` đóng vai trò cổng phân tích đầu vào. Dựa theo đồng hồ thời gian thực (hoặc `reference_time` cố định khi test), nó chuyển đổi các cụm ngày (`"hôm nay"`, `"hôm qua"`), tuần (`"tuần này/trước"`), tháng (`"tháng này/trước"`, `"t5/2026"`), quý (`"quý 2/2026"`, `"quý này/trước"`), năm (`"năm nay/ngoái/2026"`), và cửa sổ trượt (`"3 tháng gần nhất"` — gom thành `LAST-3M` hoặc tách thành 3 tháng riêng cho câu hỏi xu hướng) thành mốc ISO `datetime` chính xác. Đồng thời, từ điển 64 từ khóa/từ lóng ánh xạ về 7 trong 8 danh mục chuẩn (`Khác` là danh mục dự phòng, không có từ lóng). Mốc thời gian và danh mục đã chuẩn hóa trở thành điều kiện `WHERE` cứng cho mọi truy vấn SQL, và bộ lọc metadata ChromaDB: luôn lọc theo danh mục; lọc theo kỳ khi phạm vi là một tháng và không có bộ lọc danh mục, và lọc theo từng tháng trong luồng so sánh. Cụm chỉ năm chỉ được dùng khi câu hỏi không chứa cụm tháng/quý/tuần/ngày hẹp hơn.
* **Điểm cải tiến vượt trội:** Chặn đứng việc lẫn dữ liệu giữa các kỳ trong mọi con số được tính toán (SQL luôn bị giới hạn bởi `start_date`/`end_date` chính xác). Nếu LLM chép một con số từ chunk tóm tắt của kỳ khác, con số đó không nằm trong tập sự thật đã xác thực và bị cổng kiểm định (ADR 0010) từ chối. Đồng thời hiểu đúng ngôn ngữ giao tiếp đời thường của người Việt và hỗ trợ truy vấn đa khung thời gian linh hoạt.

| Khía cạnh | Cách làm thông thường | Cách triển khai của BudgetBot |
| :--- | :--- | :--- |
| **Xử lý mốc thời gian** | Đưa chữ thô vào vector search → dễ nhầm tháng | Quy đổi thành `start_date`/`end_date` ISO cho ngày, tuần, tháng, quý, năm, `LAST-NM` |
| **Xử lý từ lóng** | Trông chờ độ tương đồng ngữ nghĩa mơ hồ | Từ điển 64 từ khóa ánh xạ tất định về 7 trong 8 danh mục chuẩn (`Khác` = dự phòng) |

---

### ADR 0006 — Đóng gói Module Tách rời & Các Adapter Lưu trữ
> *Tài liệu: [0006-decoupled-module-packaging-and-adapters.md](./adr/0006-decoupled-module-packaging-and-adapters.md) | Mã nguồn: [pyproject.toml](../../requirements.txt), [db.py](../../pfm_rag/adapters/db.py), [vector.py](../../pfm_rag/adapters/vector.py), [app.py](../../pfm_rag/server/app.py)*

* **Vấn đề đặt ra:** Nhiều sản phẩm khóa luận chỉ chạy được như một kịch bản thử nghiệm đơn lẻ, không thể nhúng vào app thực tế vì dính chặt vào một CSDL hoặc một framework cố định. Trong thực tế, `pfm_rag` cần chạy được cả bên trong backend Python lẫn phục vụ app Next.js, React Native hoặc bot qua HTTP.
* **Cách làm thông thường & Vì sao thất bại:** Viết lẫn lộn câu lệnh `sqlite3`, lời gọi OpenAI và route API trong cùng một file khiến đội phát triển phải viết lại toàn bộ khi chuyển sang PostgreSQL hoặc đổi sang frontend khác.
* **Lý do chọn giải pháp hiện tại:** Chúng tôi đóng gói `pfm_rag` thành gói cài đặt chuẩn (`pyproject.toml`) dựa trên các interface trừu tượng (`DatabaseAdapter`, `VectorStoreAdapter`, `LLMProvider`, `EmbeddingProvider`). Hệ thống đi kèm sẵn cả `SQLiteDatabaseAdapter` (thread-safe với `RLock`, bật chế độ WAL khi dùng file CSDL) lẫn `PostgreSQLDatabaseAdapter` (`psycopg`/`psycopg2`, lưu `metadata` dạng `JSONB`), cùng lớp dịch vụ FastAPI tùy chọn (`pfm_rag.server.app`) có sẵn xác thực API key và cấu hình CORS.
* **Điểm cải tiến vượt trội:** Tích hợp **cắm là chạy thực sự** — import trực tiếp như thư viện Python, truyền `PostgreSQLDatabaseAdapter(dsn=...)` trong Python hoặc đặt biến `PFM_RAG_POSTGRES_DSN` cho server FastAPI đi kèm, hoặc chạy thành microservice REST độc lập cho Node.js/Mobile mà không phải sửa lõi RAG.

| Khía cạnh | Cách làm thông thường | Cách triển khai của BudgetBot |
| :--- | :--- | :--- |
| **Kiến trúc mã nguồn** | Kịch bản dính chặt một DB & một framework | Giao diện Adapter tách rời (`DatabaseAdapter`, `VectorStoreAdapter`, `LLMProvider`, `EmbeddingProvider`) |
| **Lưu trữ & Triển khai** | Chỉ chạy SQLite cục bộ | SQLite (WAL) + PostgreSQL (`JSONB`) + tùy chọn FastAPI REST microservice |

---

### ADR 0007 — Cô lập Dữ liệu Vector Đa người dùng (Multi-Tenant Isolation)
> *Tài liệu: [0007-multi-user-vector-isolation.md](./adr/0007-multi-user-vector-isolation.md) | Mã nguồn: [vector.py](../../pfm_rag/adapters/vector.py), [db.py](../../pfm_rag/adapters/db.py)*

* **Vấn đề đặt ra:** Sao kê và lịch sử chi tiêu là dữ liệu cá nhân nhạy cảm (thuộc phạm vi điều chỉnh của Nghị định 13/2023/ND-CP về bảo vệ dữ liệu cá nhân). Trong hệ thống nhiều người dùng, việc trả nhầm tóm tắt của User B cho User A hoặc để hai người dùng ghi đè giao dịch của nhau là lỗi bảo mật nghiêm trọng.
* **Cách làm thông thường & Vì sao thất bại:** Nhiều bản mẫu lưu chung toàn bộ vector vào một collection Chroma và coi việc truyền bộ lọc `user_id` là tùy chọn của người gọi, hoặc đặt khóa chính SQL chỉ là `PRIMARY KEY (id)`. Nếu hai user cùng dùng `id="tx_1"`, người sau sẽ ghi đè dữ liệu người trước; nếu hàm gọi quên truyền filter, dữ liệu giữa các tài khoản bị rò rỉ ngay lập tức.
* **Lý do chọn giải pháp hiện tại:** Cô lập dữ liệu được ép buộc **không thể bỏ qua** ở mọi tầng lưu trữ:
  1. `ChromaVectorAdapter` bắt buộc tham số `user_id` trong mọi hàm `upsert_chunks`, `query`, `delete_chunk`, kiểm tra `chunk.user_id == user_id`, và tự động chèn `where={"user_id": user_id}`.
  2. Cả `SQLiteDatabaseAdapter` và `PostgreSQLDatabaseAdapter` đều dùng khóa chính kép `PRIMARY KEY (user_id, id)`.
  3. `BudgetRAGEngine.sync_transactions` từ chối ngay nếu phát hiện giao dịch có `user_id` không khớp.
* **Điểm cải tiến vượt trội:** Ngăn chặn rò rỉ và ghi đè dữ liệu chéo tài khoản **ngay từ thiết kế kiến trúc**, không phụ thuộc vào việc lập trình viên bên ngoài có nhớ truyền bộ lọc hay không.

| Khía cạnh | Cách làm thông thường | Cách triển khai của BudgetBot |
| :--- | :--- | :--- |
| **Phân tách Vector** | Bộ lọc `where` tùy chọn ở phía caller | Bắt buộc `user_id` và khóa cứng `where={"user_id": user_id}` trong adapter |
| **Khóa chính SQL** | `id` toàn cục (dễ ghi đè chéo tài khoản) | Khóa chính kép `PRIMARY KEY (user_id, id)` + kiểm tra khớp quyền sở hữu |

---

### ADR 0008 — Luồng Phân tích So sánh Đa kỳ (Comparative Multi-Period Flow)
> *Tài liệu: [0008-comparative-multi-period-analysis-flow.md](./adr/0008-comparative-multi-period-analysis-flow.md) | Mã nguồn: [engine.py](../../pfm_rag/engine.py)*

* **Vấn đề đặt ra:** Một trong những nhu cầu giá trị nhất của người dùng là so sánh biến động chi tiêu qua thời gian: *"Tháng 5 tiêu tăng hay giảm so với tháng 4?"* hoặc *"Xu hướng chi ăn uống 3 tháng gần nhất ra sao?"*.
* **Cách làm thông thường & Vì sao thất bại:** RAG thông thường chỉ truy vấn một lần, gom văn bản các tháng vào prompt rồi để LLM tự trừ số và tự chia phần trăm. Kết quả là LLM thường tính nhầm dấu âm/dương, sai tỷ lệ phần trăm, hoặc bị thiếu hẳn dữ liệu của một tháng trong bước tìm kiếm Top-K.
* **Lý do chọn giải pháp hiện tại:** Khi `VietnameseNormalizer` nhận diện nhiều khung thời gian hoặc từ khóa so sánh (`"so với"`, `"tăng"`, `"giảm"`, `"xu hướng"`...), `BudgetRAGEngine` điều hướng sang `_build_comparative_context`. Luồng này chạy vòng lặp qua **toàn bộ các kỳ được hỏi (từ 2 đến N kỳ)**, gọi SQL tính riêng từng kỳ và tính bằng Python: `difference_amount` và `percentage_change` (kỳ được liệt kê đầu tiên trừ kỳ thứ hai), cùng bảng `periods_summary` có chênh lệch từng bước `delta_vs_next` / `pct_vs_next`. Thứ tự các kỳ là thứ tự được phân tích — theo thứ tự xuất hiện trong câu với kỳ tường minh (*"tháng 5 so với tháng 4"* → tháng 5 − tháng 4), từ mới đến cũ với câu hỏi xu hướng (*"xu hướng 3 tháng gần nhất"*). Nếu câu hỏi chỉ nêu một kỳ (*"so với tháng trước"*), tháng hiện tại (hoặc tháng trước) được tự động bổ sung. Sau đó luồng thu thập 2 chunk (lọc theo tháng) và giao dịch dẫn chứng cho từng kỳ rồi mới gửi bảng so sánh đã tính sẵn cho LLM diễn giải. `percentage_change` trả về `0.0` khi kỳ gốc so sánh không có chi tiêu.
* **Điểm cải tiến vượt trội:** Đảm bảo **0% sai số** khi tính chênh lệch và phần trăm tăng/giảm, đồng thời hỗ trợ phân tích xu hướng nhiều tháng liên tiếp.

| Khía cạnh | Cách làm thông thường | Cách triển khai của BudgetBot |
| :--- | :--- | :--- |
| **Tính chênh lệch & %** | LLM tự làm phép trừ và chia trong prompt | SQL tính từng kỳ + Python tính chính xác `difference_amount` và `percentage_change` |
| **Phân tích nhiều tháng** | 1 lượt Top-K dễ bỏ sót các tháng cũ | Vòng lặp trích xuất số liệu, chunk và bằng chứng cho cả 2..N kỳ |

---

### ADR 0009 — Phát hiện Chi tiêu Bất thường bằng Thống kê
> *Tài liệu: [0009-statistical-anomaly-detection.md](./adr/0009-statistical-anomaly-detection.md) | Mã nguồn: [anomaly.py](../../pfm_rag/anomaly.py), [engine.py](../../pfm_rag/engine.py)*

* **Vấn đề đặt ra:** Người dùng thường hỏi *"Tháng này có khoản chi nào bất thường không?"*. Nhưng thế nào là "bất thường" phụ thuộc hoàn toàn vào ngữ cảnh danh mục: một bữa hải sản 850.000 VNĐ là đột biến nếu bữa trưa thường ngày chỉ 45.000 VNĐ, trong khi tiền thuê nhà 3.000.000 VNĐ lặp lại hằng tháng là bình thường.
* **Cách làm thông thường & Vì sao thất bại:** Nếu hỏi LLM *"Khoản nào trông bất thường?"* trên vài giao dịch gần nhất, LLM đánh giá hoàn toàn cảm tính — nó thường gắn cờ nhầm tiền nhà chỉ vì số tiền to nhất, đồng thời bỏ sót các khoản đột biến xảy ra vào đầu tháng.
* **Lý do chọn giải pháp hiện tại:** `AnomalyDetector` gom chi tiêu **theo từng danh mục**, tính giá trị trung bình ($\mu$), độ lệch chuẩn mẫu ($\sigma$) và chỉ số $Z = (x - \mu) / \sigma$. Các khoản có $Z \ge 2.0$ được gắn cờ bằng toán học. Với danh mục có dưới 8 mẫu, ngưỡng được hạ xuống $\min(2.0,\ 0.95\,(n-1)/\sqrt{n})$, vì với mẫu nhỏ, Z-score lớn nhất có thể đạt chỉ là $(n-1)/\sqrt{n}$ (ví dụ 1,15 khi $n = 3$). Danh mục có dưới 3 mẫu không có $\sigma$ ý nghĩa nên áp dụng quy tắc chiếm ưu thế: gắn cờ nếu giao dịch chiếm $\ge 50\%$ tổng danh mục **và** $> 500.000\text{ VNĐ}$ (báo cáo với $Z = 2.0$ giữ chỗ). Trong hội thoại, khi câu hỏi được phân loại là `anomaly_check` (từ khóa như *"bất thường"*, *"đột biến"*, *"lớn nhất"*, *"cao nhất"*), `_build_standard_context` chạy bộ phát hiện trên **toàn bộ giao dịch trong kỳ** (chứ không chỉ 10 dòng dẫn chứng) rồi đưa 3 điểm bất thường cao nhất vào prompt và `evidence_transactions`. `detect_anomalies()` và `GET /api/anomalies` trả về danh sách đầy đủ, theo một tháng hoặc toàn bộ lịch sử.
* **Lưu ý về mức nền:** Mức nền chính là tập giao dịch được quét. Khi quét một tháng, một khoản tiền nhà duy nhất rơi vào quy tắc mẫu nhỏ và **bị** gắn cờ (benchmark tháng 05/2026: tiền nhà 3.000.000 bị gắn cờ cùng bữa hải sản 850.000 với $Z = 4,01$). Khi quét toàn bộ lịch sử benchmark, tiền nhà có mức nền nhiều tháng và không bị gắn cờ. Trong phân loại ý định, từ khóa bất thường mạnh (*"bất thường"*, *"đột biến"*, *"kỷ lục"*) được ưu tiên hơn từ so sánh chung như *"tăng"* (nên *"…tăng đột biến trong tháng 05/2026…"* chạy phát hiện bất thường), trong khi cụm so sánh tường minh (*"so với"*, *"so sánh"*, *"chênh lệch"*) hoặc ≥ 2 kỳ vẫn đi vào luồng so sánh.
* **Điểm cải tiến vượt trội:** Cảnh báo khách quan dựa trên thói quen thống kê của chính người dùng theo từng danh mục, không bỏ sót các khoản chi đột biến đầu tháng.

| Khía cạnh | Cách làm thông thường | Cách triển khai của BudgetBot |
| :--- | :--- | :--- |
| **Phương pháp phát hiện** | LLM đoán cảm tính trên vài dòng dữ liệu | Thống kê Z-score ($\mu + 2\sigma$) theo từng danh mục trên toàn bộ kỳ |
| **Hiểu ngữ cảnh danh mục** | Dễ nhầm khoản cố định lớn (tiền nhà) là bất thường | So sánh từng giao dịch với mức nền của chính danh mục đó; khoản cố định lặp lại được coi là bình thường khi tập quét có ≥ 3 mẫu (ví dụ quét toàn bộ lịch sử) |

---

### ADR 0010 — Cổng Kiểm định Độ trung thực Hậu sinh (Faithfulness Gate)
> *Tài liệu: [0010-faithfulness-verification-gate.md](./adr/0010-faithfulness-verification-gate.md) | Mã nguồn: [verification.py](../../pfm_rag/verification.py), [engine.py](../../pfm_rag/engine.py)*

* **Vấn đề đặt ra:** Ngay cả khi đã cung cấp số liệu SQL đúng trong prompt, LLM vẫn có xác suất nhỏ tự làm tròn sai hoặc nhớ nhầm một con số. Trong quản lý tài chính, chỉ cần một con số bịa đặt là mất uy tín ứng dụng và không đạt mục tiêu khóa luận ($\text{Faithfulness} \ge 80\%$).
* **Cách làm thông thường & Vì sao thất bại:** Đa số hệ thống chỉ dặn trong system prompt (*"Không được bịa số"*), rồi trả thẳng câu trả lời của LLM cho người dùng mà không hề kiểm tra lại đầu ra.
* **Lý do chọn giải pháp hiện tại:** Mọi câu trả lời nháp đều phải đi qua `FaithfulnessVerifier.verify(...)` trong `BudgetRAGEngine.ask`:
  1. **Trích xuất thông minh:** Tự động bỏ qua ngày tháng (`15/05/2026`, `05/2026`, `năm 2026`) và số năm (`1900–2100`) để không bắt nhầm, rồi tách mọi số tiền dấu chấm/phẩy, dạng viết tắt (`850k`, `4.5tr`) và phần trăm.
  2. **Đối soát dữ liệu gốc:** Kiểm tra từng con số với tập sự thật trong `metrics` (gồm cả trị tuyệt đối của chênh lệch và tỷ lệ phần trăm danh mục) và `evidence_transactions` (dung sai làm tròn max(1 VNĐ, 1% giá trị sự thật)). Các con số chỉ xuất hiện trong chunk tóm tắt truy xuất *không* thuộc tập sự thật, nên con số của kỳ khác không thể lọt qua.
  3. **Tự sửa & Thay thế an toàn:** Nếu phát hiện số không xác thực, hệ thống yêu cầu LLM tự sửa 1 lần kèm con số sai cụ thể (tổng cộng 2 lần sinh). Nếu LLM vẫn sai sau khi thử lại, `_build_deterministic_fallback_answer` sẽ **thay thế hoàn toàn** bản nháp sai bằng bản tổng hợp SQL chính xác 100% + bảng giao dịch (lưu lại `rejected_draft` trong `execution_trace`). Khi đó `verification_status` là `failed` và `faithfulness_score` giữ điểm của bản nháp bị loại, nên kết quả đánh giá không bao giờ bị thổi phồng nhờ bản dự phòng.
* **Điểm cải tiến vượt trội:** Mọi số tiền và tỷ lệ phần trăm trong câu trả lời đều được đối chiếu với sự thật đã xác thực bằng SQL trước khi tới người dùng, và bản nháp sai 2 lần sẽ bị thay thế trong trường `answer` — kể cả khi LLM bên dưới hoạt động thất thường. **Phạm vi đảm bảo:** bộ kiểm toán kiểm tra *giá trị* chứ không kiểm tra *ngữ cảnh gán* (một con số đúng đặt sai câu vẫn khớp sự thật), và số nguyên dưới 4 chữ số không kèm đơn vị hoặc `%` (ví dụ *"5 giao dịch"*) không được trích xuất.

| Khía cạnh | Cách làm thông thường | Cách triển khai của BudgetBot |
| :--- | :--- | :--- |
| **Kiểm soát sau khi sinh** | Không có (tin tưởng hoàn toàn vào prompt) | Bộ kiểm toán số liệu tự động (`FaithfulnessVerifier`) |
| **Khi LLM bịa số** | Gửi thẳng số sai tới người dùng | Tự sửa 1 lần (tổng 2 lần sinh) → thay thế cứng bằng bản tóm tắt SQL tất định |

---

### ADR 0011 — Bộ Đánh giá Định lượng & Tích hợp RAGAS
> *Tài liệu: [0011-built-in-ragas-evaluation-harness.md](./adr/0011-built-in-ragas-evaluation-harness.md) | Mã nguồn: [runner.py](../../pfm_rag/evaluation/runner.py), [dataset.json](../../pfm_rag/evaluation/dataset.json)*

* **Vấn đề đặt ra:** Để chứng minh chất lượng hệ thống trong khóa luận tốt nghiệp, chúng ta cần đo lường định lượng và tái lập được 3 chỉ số **Faithfulness**, **Context Precision**, và **Context Recall** trên một bộ dữ liệu chuẩn, thay vì đánh giá cảm tính bằng tay.
* **Cách làm thông thường & Vì sao thất bại:** Các script thử nghiệm rời rạc ngoài dự án rất dễ lệch phiên bản với mã nguồn chính, thiếu bộ câu hỏi Ground Truth chuẩn hóa và buộc sinh viên phải chép tay số liệu vào báo cáo.
* **Lý do chọn giải pháp hiện tại:** Chúng tôi tích hợp sẵn gói `pfm_rag.evaluation` ngay trong thư viện, đi kèm **28 kịch bản câu hỏi tiếng Việt chuẩn hóa** (`dataset.json`) bao phủ từ truy vấn đơn kỳ, đa danh mục, so sánh hai kỳ, 2 tháng gần nhất, quý, năm cho tới kiểm tra không có dữ liệu và chi tiêu bất thường. `EvaluationRunner` hỗ trợ cả chế độ kiểm định tất định lẫn **RAGAS** LLM-as-judge (`--ragas`), và tích hợp sẵn `to_markdown_table` (`--markdown`) cùng `to_latex_table` (`--latex`). Benchmark chạy trên 33 giao dịch tổng hợp (tháng 4–5/2026) với đồng hồ cố định tại 31/05/2026 23:59:59.
* **Ý nghĩa các điểm tất định:** Khi không dùng `--ragas`, ba điểm số là các chỉ số đại diện dựa trên luật, không phải định nghĩa LLM-judge của RAGAS. **Faithfulness** là điểm của cổng kiểm định: tỷ lệ con số trong câu trả lời khớp sự thật đã xác thực, hoặc 1,0 khi câu trả lời không chứa con số nào. **Context Precision** là tỷ lệ nhãn kỳ/danh mục kỳ vọng xuất hiện trong truy vấn đã phân tích. **Context Recall** bằng 1 nếu con số ground-truth nằm trong tập sự thật đã xác thực (`metrics` + `evidence_transactions`), ngược lại bằng 0. Với `--ragas` (cần `pip install -e ".[eval]"` và một LLM làm giám khảo, mặc định là OpenAI), các điểm `faithfulness`, `context_precision` và `context_recall` của RAGAS sẽ thay thế chúng.
* **Điểm cải tiến vượt trội:** Chỉ với một câu lệnh duy nhất, bất kỳ ai cũng có thể chạy lại toàn bộ benchmark khóa luận và xuất thẳng bảng số liệu Markdown/LaTeX chuẩn xác.

| Khía cạnh | Cách làm thông thường | Cách triển khai của BudgetBot |
| :--- | :--- | :--- |
| **Khả năng tái lập** | Script rời rạc bên ngoài dễ lỗi thời | Module `pfm_rag.evaluation` tích hợp sẵn với 28 kịch bản Ground Truth |
| **Báo cáo & RAGAS** | Tự tính và kẻ bảng thủ công | Hỗ trợ `--ragas` và xuất tự động bảng `--markdown` / `--latex` |

> [!IMPORTANT]
> Khi không có `OPENAI_API_KEY`, hệ thống dùng `MockLLMProvider` với câu trả lời không chứa con số nào, nên Faithfulness tất định luôn đạt 100% một cách hiển nhiên (chạy mock hiện cho kết quả 100% / 100% / 100%). Chỉ báo cáo kết quả khóa luận từ lần chạy với LLM thật; bộ chạy sẽ in cảnh báo khi ở chế độ mock.

---

### ADR 0012 — Cấu hình Mô hình Mặc định & Phương án Dự phòng Offline
> *Tài liệu: [0012-model-provider-defaults-and-pluggable-fallback.md](./adr/0012-model-provider-defaults-and-pluggable-fallback.md) | Mã nguồn: [providers.py](../../pfm_rag/adapters/providers.py), [engine.py](../../pfm_rag/engine.py)*

* **Vấn đề đặt ra:** Các mô hình đám mây (`gpt-4o-mini`, `text-embedding-3-small`) cho độ chính xác rất cao, nhưng nếu hệ thống chỉ chạy được với OpenAI thì không thể kiểm thử khi mất mạng, tốn tiền API mỗi lần chạy unit test và không thể triển khai mô hình tiếng Việt mã nguồn mở chạy nội bộ.
* **Cách làm thông thường & Vì sao thất bại:** Gọi thẳng `OpenAI(...)` trong logic nghiệp vụ khiến mọi bài test tự động đều thất bại khi thiếu API key, đồng thời rất khó thay bằng mô hình embedding tiếng Việt nội bộ.
* **Lý do chọn giải pháp hiện tại:** Hệ thống chuẩn hóa 2 interface `LLMProvider` và `EmbeddingProvider`. Mặc định dùng OpenAI có cấu hình timeout và retry. Khi đặt `PFM_RAG_EMBEDDING_PROVIDER=local`, hệ thống chuyển sang `SentenceTransformerEmbeddingProvider` (mặc định dùng `bkai-foundation-models/vietnamese-bi-encoder`) để chạy embedding tiếng Việt **hoàn toàn offline** sau một lần tải mô hình (LLM vẫn là OpenAI hoặc bất kỳ `LLMProvider` nào được truyền vào). Khi thiếu API key trong môi trường phát triển/CI, bộ `Mock*` tự động kích hoạt để test không tốn phí — và có cờ `PFM_RAG_ALLOW_MOCK=false` giúp môi trường production báo lỗi ngay nếu quên cấu hình key.
* **Điểm cải tiến vượt trội:** Kết hợp độ chính xác cao của Cloud LLM khi chạy thật, chi phí bằng 0 cho CI/test, và khả năng chạy embedding tiếng Việt hoàn toàn offline chỉ bằng một biến môi trường.

| Khía cạnh | Cách làm thông thường | Cách triển khai của BudgetBot |
| :--- | :--- | :--- |
| **Cloud vs. Offline** | Khóa cứng vào OpenAI API | Mặc định OpenAI + hỗ trợ `SentenceTransformerEmbeddingProvider` (`vietnamese-bi-encoder`) |
| **An toàn vận hành** | Test lỗi khi thiếu key hoặc âm thầm chạy sai ở prod | `Mock*` cho CI/offline + `PFM_RAG_ALLOW_MOCK=false` chặn chạy giả lập ở production |

---

### ADR 0013 — Lược đồ Giao dịch Chuẩn & Nhập Sao kê CSV Ngân hàng
> *Tài liệu: [0013-canonical-transaction-schema-and-csv-ingestion.md](./adr/0013-canonical-transaction-schema-and-csv-ingestion.md) | Mã nguồn: [schema.py](../../pfm_rag/schema.py), [csv_importer.py](../../pfm_rag/ingestion/csv_importer.py)*

* **Vấn đề đặt ra:** Dữ liệu đầu vào đến từ nhiều nguồn khác nhau: sao kê CSV của Vietcombank, MB Bank, TPBank, Techcombank, dữ liệu app hoặc bộ dữ liệu mẫu. File CSV tiếng Việt xuất từ Excel thường dính ký tự UTF-8 BOM, tên cột đa dạng (`"Số tiền ghi nợ"` vs `"Debit"`), 7 kiểu định dạng ngày và dấu chấm/phẩy lẫn lộn (`1.000.000` vs `1,000,000.50`).
* **Cách làm thông thường & Vì sao thất bại:** Viết các đoạn code đọc dict rời rạc cho từng ngân hàng rất dễ sinh lỗi âm thầm (như biến `100.000` thành `100.0` hoặc sập parser khi gặp header có BOM).
* **Lý do chọn giải pháp hiện tại:** Toàn bộ hệ thống dùng chung một Pydantic schema `Transaction` có kiểm định kiểu dữ liệu (`id`, `user_id`, `date`, `amount`, `category`, `description`, `wallet_type`, `is_income`, `metadata`). Đi kèm là `BankCSVImporter.parse_csv` tự động cắt bỏ UTF-8 BOM, ánh xạ tên cột tiếng Việt lẫn tiếng Anh, nhận diện 7 định dạng ngày, phân biệt thu/chi (`is_income`) và làm sạch số tiền chuẩn xác. Dòng không có số tiền ghi nợ lẫn ghi có sẽ bị bỏ qua, danh mục trống mặc định là `"Khác"`, và ngày không khớp định dạng nào trong 7 định dạng sẽ lấy thời điểm nhập (`datetime.now()`) thay vì bị từ chối — nên kiểm tra ngày ở tầng nguồn nếu cần độ chặt chẽ.
* **Điểm cải tiến vượt trội:** Bất kỳ sao kê ngân hàng hay bản ghi DB nào cũng được đưa về một chuẩn dữ liệu duy nhất chỉ qua 1 lời gọi hàm, loại bỏ lỗi sai định dạng ở các tầng tính toán phía sau.

| Khía cạnh | Cách làm thông thường | Cách triển khai của BudgetBot |
| :--- | :--- | :--- |
| **Chuẩn dữ liệu** | Dictionary rời rạc không kiểm tra kiểu | Pydantic `Transaction` thống nhất xuyên suốt toàn hệ thống |
| **Đọc CSV ngân hàng** | Parser cứng cho 1 định dạng duy nhất | `BankCSVImporter` xử lý BOM, tên cột VN/EN, 7 kiểu ngày và tiền tệ chấm/phẩy |

---

### ADR 0014 — Giao diện Facade Cấp cao (`BudgetRAGEngine`)
> *Tài liệu: [0014-high-level-facade-api.md](./adr/0014-high-level-facade-api.md) | Mã nguồn: [engine.py](../../pfm_rag/engine.py), [__init__.py](../../pfm_rag/__init__.py)*

* **Vấn đề đặt ra:** Ngay cả khi từng thành phần bên trong hoạt động tốt, việc tích hợp sẽ rất vất vả nếu lập trình viên app phải tự khởi tạo normalizer, SQL adapter, vector store, prompt builder, LLM và bộ kiểm định ở mọi nơi sử dụng.
* **Cách làm thông thường & Vì sao thất bại:** Để lộ toàn bộ các bước nội bộ buộc mọi ứng dụng gọi phải lặp lại 50+ dòng code kết nối rườm rà, dễ sai thứ tự thực thi.
* **Lý do chọn giải pháp hiện tại:** Lớp `BudgetRAGEngine` đóng vai trò một **Facade** thống nhất, cung cấp các phương thức cấp cao rõ ràng: `sync_transactions()`, `ask()`, `detect_anomalies()`, `handle_category_correction()` và `delete_transaction()`. Người dùng nâng cao vẫn có thể truyền adapter riêng qua constructor, trong khi nhu cầu phổ thông chỉ cần 3 dòng Python.
* **Điểm cải tiến vượt trội:** Hạ rào cản tích hợp từ hàng chục dòng code kết nối xuống còn một điểm vào duy nhất, được kiểm định đầu vào/đầu ra hoàn toàn bằng Pydantic.

| Khía cạnh | Cách làm thông thường | Cách triển khai của BudgetBot |
| :--- | :--- | :--- |
| **Độ phức tạp tích hợp** | Ứng dụng phải tự nối 5+ module nội bộ | Một lớp Facade `BudgetRAGEngine` (`sync_transactions`, `ask`, `detect_anomalies`) |
| **Khả năng mở rộng** | Khó thay thế thành phần con | Chạy ngay với mặc định, đồng thời cho phép inject từng adapter |

---

### ADR 0015 — Hook Cập nhật Khi Người dùng Sửa Danh mục (Smart Input)
> *Tài liệu: [0015-smart-input-category-correction-hook.md](./adr/0015-smart-input-category-correction-hook.md) | Mã nguồn: [engine.py](../../pfm_rag/engine.py), [app.py](../../pfm_rag/server/app.py)*

* **Vấn đề đặt ra:** Trong kiến trúc 2 trụ cột của BudgetBot, **Smart Input** tự động phân loại giao dịch mới (ví dụ xếp tiền mừng cưới vào `"Khác"`), còn **Smart Insight** giải đáp câu hỏi chi tiêu. Khi người dùng sửa tay giao dịch đó sang `"Giải trí"`, câu trả lời của chatbot phải cập nhật ngay lập tức theo nhãn mới.
* **Cách làm thông thường & Vì sao thất bại:** Phần lớn ứng dụng chỉ cập nhật cột danh mục trong SQL mà quên đồng bộ Vector DB. Hệ quả là biểu đồ app hiển thị số mới, nhưng chatbot AI lại đọc tóm tắt cũ — gây ra hai câu trả lời mâu thuẫn nhau trong cùng một ứng dụng.
* **Lý do chọn giải pháp hiện tại:** `BudgetRAGEngine.handle_category_correction(user_id, transaction_id, new_category, old_category=None)` (cùng endpoint `POST /api/category-correction`) cập nhật bản ghi trong SQL rồi lập tức kích hoạt `_reindex_period` cho **duy nhất** danh mục cũ, danh mục mới và bản tổng quan của tháng đó — đồng thời xóa bỏ chunk danh mục cũ nếu không còn giao dịch nào thuộc danh mục đó nữa.
* **Điểm cải tiến vượt trội:** Giữ cho Smart Input và Smart Insight đồng bộ — việc tái lập chỉ mục hoàn tất ngay trong cùng lời gọi, trước khi API phản hồi — mà không làm hai module phụ thuộc chéo vào code của nhau.

| Khía cạnh | Cách làm thông thường | Cách triển khai của BudgetBot |
| :--- | :--- | :--- |
| **Sau khi người dùng sửa nhãn** | SQL cập nhật nhưng Vector DB bị cũ → AI trả lời mâu thuẫn | Hook cập nhật SQL + tái lập chỉ mục tức thì đúng danh mục cũ/mới & tổng quan |
| **Khi danh mục cũ bị rỗng** | Chunk danh mục cũ vẫn tồn tại gây nhiễu tìm kiếm | Tự động xóa chunk danh mục cũ khỏi ChromaDB |

---

## Phần 4 — Tài Liệu Kỹ Thuật & Hướng Dẫn Tích Hợp

### 4.1 Bản đồ Mã nguồn

| Tập tin | Vai trò |
| :--- | :--- |
| [pfm_rag/__init__.py](../../pfm_rag/__init__.py) | Điểm xuất công khai của thư viện (`BudgetRAGEngine`, các schema và công cụ). |
| [pfm_rag/schema.py](../../pfm_rag/schema.py) | Các Pydantic model (`Transaction`, `AggregatedChunk`, `TemporalScope`, `NormalizedQuery`, `AnomalyReport`, `BudgetResponse`). |
| [pfm_rag/normalizer.py](../../pfm_rag/normalizer.py) | Bộ tách thời gian tiếng Việt, từ điển danh mục lóng và phân loại ý định câu hỏi. |
| [pfm_rag/aggregator.py](../../pfm_rag/aggregator.py) | Bộ tổng hợp chunk theo tháng/danh mục (`AggregationEngine`) và định dạng tiền VNĐ. |
| [pfm_rag/anomaly.py](../../pfm_rag/anomaly.py) | Bộ phát hiện chi tiêu đột biến theo Z-score (`AnomalyDetector`). |
| [pfm_rag/verification.py](../../pfm_rag/verification.py) | Bộ kiểm toán số liệu hậu sinh (`FaithfulnessVerifier`). |
| [pfm_rag/engine.py](../../pfm_rag/engine.py) | Lớp điều phối trung tâm `BudgetRAGEngine`. |
| [pfm_rag/adapters/db.py](../../pfm_rag/adapters/db.py) | `DatabaseAdapter`, `SQLiteDatabaseAdapter`, `PostgreSQLDatabaseAdapter`. |
| [pfm_rag/adapters/vector.py](../../pfm_rag/adapters/vector.py) | `VectorStoreAdapter`, `ChromaVectorAdapter`. |
| [pfm_rag/adapters/providers.py](../../pfm_rag/adapters/providers.py) | Adapter OpenAI, `SentenceTransformerEmbeddingProvider` (local), `Mock*`, và `ProviderError`. |
| [pfm_rag/ingestion/csv_importer.py](../../pfm_rag/ingestion/csv_importer.py) | Bộ đọc và chuẩn hóa sao kê CSV ngân hàng (`BankCSVImporter`). |
| [pfm_rag/server/app.py](../../pfm_rag/server/app.py) | Dịch vụ FastAPI REST (`create_app`, xác thực API key, CORS, các endpoint). |
| [pfm_rag/evaluation/runner.py](../../pfm_rag/evaluation/runner.py) | Bộ chạy benchmark 28 câu hỏi, tích hợp RAGAS và xuất bảng Markdown/LaTeX. |
| [examples/interactive_cli.py](../../interactive_cli.py) | Giao diện chat tương tác trên terminal để kiểm thử trực tiếp. |
| [tests/test_pfm_rag.py](../../tests/test_pfm_rag.py) | Bộ kiểm thử đơn vị và tích hợp (23 test case). |

---

### 4.2 Các Endpoint REST API ([app.py](../../pfm_rag/server/app.py))

Khi cấu hình `PFM_RAG_API_KEY`, mọi endpoint (trừ `/api/health`) đều yêu cầu header `X-API-Key: <key>` hoặc `Authorization: Bearer <key>`.

| Phương thức & Đường dẫn | Chức năng |
| :--- | :--- |
| `GET /api/health` | Trả về trạng thái hệ thống, `db_backend` (`sqlite`/`postgresql`), `llm_mode`, `embedding_mode` và `auth_enabled`. |
| `POST /api/transactions/sync` | Kiểm tra khớp `user_id`, lưu giao dịch và tái lập chỉ mục gia tăng cho các tháng/danh mục bị ảnh hưởng. |
| `POST /api/transactions/import-csv` | Nhận nội dung CSV sao kê, phân tích qua `BankCSVImporter` rồi đồng bộ & lập chỉ mục. |
| `DELETE /api/transactions/{transaction_id}?user_id=...` | Xóa giao dịch khỏi SQL và cập nhật/dọn dẹp chunk trong ChromaDB. |
| `POST /api/chat` | Chạy toàn bộ pipeline RAG (hỗ trợ `history` hội thoại nhiều lượt) và trả về `BudgetResponse`. |
| `GET /api/anomalies?user_id=...&period=YYYY-MM` | Quét các khoản chi tiêu đột biến theo thống kê (toàn bộ hoặc theo 1 tháng). |
| `POST /api/category-correction` | Cập nhật danh mục mới cho giao dịch và kích hoạt tái lập chỉ mục tức thì. |

---

### 4.3 Biến Môi Trường Cấu Hình ([.env.example](../../.env.example))

| Biến | Mặc định (trong code) | Nơi đọc | Mô tả |
| :--- | :--- | :--- | :--- |
| `OPENAI_API_KEY` | *(trống)* | Engine + server | API key OpenAI cho `gpt-4o-mini` và `text-embedding-3-small`. |
| `PFM_RAG_EMBEDDING_PROVIDER` | *(trống)* | Engine + server | Đặt `local` để dùng `SentenceTransformerEmbeddingProvider` chạy offline. |
| `PFM_RAG_EMBEDDING_MODEL` | `bkai-foundation-models/vietnamese-bi-encoder` | Engine + server | Tên mô hình HuggingFace khi `PFM_RAG_EMBEDDING_PROVIDER=local`. |
| `PFM_RAG_DB_PATH` | `./data/pfm_rag.db` | Chỉ server | Đường dẫn file SQLite (dùng khi không đặt `PFM_RAG_POSTGRES_DSN`). |
| `PFM_RAG_POSTGRES_DSN` | *(trống)* | Chỉ server | Chuỗi kết nối PostgreSQL (được ưu tiên hơn SQLite; hỗ trợ cả `DATABASE_URL`). |
| `PFM_RAG_CHROMA_DIR` | `./data/chroma` | Chỉ server | Thư mục lưu trữ ChromaDB bền vững (`:memory:` nếu chỉ chạy tạm trên RAM). |
| `PFM_RAG_ALLOW_MOCK` | `true` | Engine + server | Đặt `false` ở môi trường production để báo lỗi ngay nếu thiếu `OPENAI_API_KEY`. |
| `PFM_RAG_API_KEY` | *(trống)* | Chỉ server | Khóa bí mật bật xác thực cho REST API FastAPI. |
| `PFM_RAG_CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` | Chỉ server | Danh sách domain trình duyệt được phép gọi API (phân tách bởi dấu phẩy). |

> [!NOTE]
> Các biến **Chỉ server** được `pfm_rag.server.app` đọc khi dựng engine mặc định. Khởi tạo trực tiếp `BudgetRAGEngine()` trong Python sẽ dùng SQLite **trên RAM** và collection ChromaDB **trên RAM** (mất dữ liệu khi tiến trình kết thúc), trừ khi bạn truyền `db_adapter=` / `vector_adapter=`. Mã nguồn không tự đọc file `.env` — hãy export biến môi trường hoặc dùng `uvicorn --env-file .env`. File `.env.example` chứa giá trị thiên về production (`PFM_RAG_ALLOW_MOCK=false`, `PFM_RAG_API_KEY` giữ chỗ), khác với giá trị mặc định trong code ở bảng trên.

---

### 4.4 Cài đặt & Các Lệnh Thường Dùng

```bash
# 1. Cài đặt gói cốt lõi + FastAPI server + công cụ test
pip install -e ".[server,dev]"

# Tùy chọn mở rộng: PostgreSQL, embedding offline, hoặc RAGAS
pip install -e ".[postgres,local,eval]"

# 2. Chạy toàn bộ 23 test tự động
pytest -v

# 3. Chat tương tác trực tiếp trên terminal với dữ liệu mẫu 3 tháng
python examples/interactive_cli.py

# 4. Khởi chạy server FastAPI (mở Swagger UI tương tác tại http://localhost:8000/docs)
uvicorn pfm_rag.server.app:app --host 0.0.0.0 --port 8000 --reload

# 5. Chạy đánh giá 28 kịch bản và xuất bảng Markdown + LaTeX cho khóa luận
#    (đặt OPENAI_API_KEY trước; thêm --ragas để chấm điểm RAGAS bằng LLM)
python -m pfm_rag.evaluation.runner --markdown eval_report.md --latex eval_table.tex
```

---

### 4.5 Giới hạn đã biết & Ranh giới thiết kế

Các hành vi dưới đây là chủ đích thiết kế hoặc chưa được xử lý. Chúng được liệt kê để mọi khẳng định ở trên đều có thể đối chiếu với mã nguồn.

| Hạng mục | Hành vi hiện tại | Mã nguồn |
| :--- | :--- | :--- |
| **Bộ lọc kỳ của ngữ cảnh vector** | Với câu trả lời một kỳ, bộ lọc kỳ của ChromaDB chỉ áp dụng cho phạm vi một tháng và không có bộ lọc danh mục. Khi có danh mục, hoặc với phạm vi quý/năm/cửa sổ trượt/tuần/ngày, tóm tắt của kỳ khác có thể được lấy làm ngữ cảnh diễn giải. Số liệu không bị ảnh hưởng: chỉ số SQL luôn bị giới hạn theo ngày, và con số trong chunk không được bộ kiểm định chấp nhận. | [engine.py](../../pfm_rag/engine.py) `_build_standard_context` |
| **Số lượng bằng chứng** | Giới hạn 10 dòng mới nhất (một kỳ) hoặc `max(3, ⌊10/N⌋)` mỗi kỳ (so sánh), cộng tối đa 3 khoản bất thường. Câu trả lời dự phòng tất định liệt kê 5 dòng. | [engine.py](../../pfm_rag/engine.py) |
| **Phạm vi bộ kiểm định** | Kiểm tra số tiền (≥ 4 chữ số, phân tách chấm/phẩy, `k`/`tr`/`triệu`/`nghìn`, hậu tố `VNĐ`/`đ`) và phần trăm theo giá trị, dung sai max(1 VNĐ, 1%). Không kiểm tra số nguyên dưới 4 chữ số hay con số được gán cho chỉ số nào. | [verification.py](../../pfm_rag/verification.py) |
| **Thứ tự ưu tiên ý định** | 6 mức ưu tiên: (1) ≥ 2 kỳ hoặc từ so sánh tường minh (`so với`, `so sánh`, `chênh lệch`) → so sánh; (2) từ bất thường mạnh (`bất thường`, `đột biến`, `kỷ lục`) → phát hiện bất thường; (3) từ so sánh chung (`tăng`, `giảm`, `hơn`, …) → so sánh; (4) so sánh nhất (`lớn nhất`, `cao nhất`, …) → phát hiện bất thường; (5) từ khóa số liệu → tra cứu số liệu; (6) tìm kiếm ngữ nghĩa. Do đó câu có từ so sánh nhất kèm từ so sánh chung sẽ vào luồng so sánh, và câu hỏi bất thường có so sánh giữa các kỳ (*"tăng đột biến so với tháng trước"*) sẽ chạy so sánh mà không chạy bộ phát hiện bất thường. | [normalizer.py](../../pfm_rag/normalizer.py) `detect_intent` |
| **Bất thường mẫu nhỏ** | Danh mục có < 3 giao dịch trong tập quét dùng quy tắc chiếm ưu thế, nên một hóa đơn lớn đơn lẻ (ví dụ tiền nhà hằng tháng) bị gắn cờ khi quét một tháng. | [anomaly.py](../../pfm_rag/anomaly.py) |
| **Dấu chênh lệch & kỳ gốc bằng 0** | Chênh lệch = kỳ liệt kê đầu − kỳ liệt kê thứ hai; `percentage_change = 0.0` khi kỳ gốc không có chi tiêu. | [engine.py](../../pfm_rag/engine.py) `_build_comparative_context` |
| **Ngày trong CSV** | Ngày không khớp định dạng nào trong 7 định dạng sẽ lấy `datetime.now()`. | [csv_importer.py](../../pfm_rag/ingestion/csv_importer.py) |
| **Lưu trữ mặc định** | `BudgetRAGEngine()` không truyền adapter sẽ chạy hoàn toàn trên RAM; chỉ server FastAPI lưu trữ bền vững theo mặc định. | [engine.py](../../pfm_rag/engine.py), [app.py](../../pfm_rag/server/app.py) |
| **Đánh giá tất định** | Chỉ số đại diện (xem ADR 0011); Faithfulness luôn đạt 100% một cách hiển nhiên với LLM mock. | [runner.py](../../pfm_rag/evaluation/runner.py) |
