# Tài Liệu Hệ Thống BudgetBot RAG & Tích Hợp Vào `budgetbot-aws`

> **Mục đích tài liệu này:** Giúp bạn hiểu trọn vẹn hệ thống từ con số 0 (không cần biết lập trình hay AI/ML):
> 1. **Hệ thống hoạt động như thế nào** bằng ví dụ đời thường dễ hình dung.
> 2. **Chúng ta đã làm chính xác những gì** khi tích hợp module `pfm_rag` vào ứng dụng thực tế `budgetbot-aws` (Backend FastAPI, PostgreSQL/SQLite, NLP, LangChain và giao diện React).
> 3. **Giải thích chi tiết 4 Nhóm tính năng (4 Buckets) & toàn bộ 15 ADR** theo phong cách trực quan, dễ học để trình bày và bảo vệ khóa luận.
> 4. **Hướng dẫn chạy demo đầy đủ cả Backend + Frontend** từng bước từ cài đặt đến kịch bản thuyết trình trực tiếp.

---

## Mục Lục

1. [Phần 1 — Hệ Thống Hoạt Động Như Thế Nào? (Dễ Hiểu Cho Người Mới)](#phần-1--hệ-thống-hoạt-động-như-thế-nào-dễ-hiểu-cho-người-mới)
2. [Phần 2 — Chúng Ta Đã Làm Gì Khi Tích Hợp Vào `budgetbot-aws`?](#phần-2--chúng-ta-đã-làm-gì-khi-tích-hợp-vào-budgetbot-aws)
3. [Phần 3 — Giải Thích 4 Nhóm Tính Năng (4 Buckets) & Toàn Bộ 15 ADR](#phần-3--giải-thích-4-nhóm-tính-năng-4-buckets--toàn-bộ-15-adr)
   - [Bucket 1 — Tổ chức & Làm sạch dữ liệu chi tiêu (ADR 0013, 0001, 0004, 0015)](#bucket-1--tổ-chức--làm-sạch-dữ-liệu-chi-tiêu)
   - [Bucket 2 — Hiểu câu hỏi, Tính toán đúng, So sánh & Tìm bất thường (ADR 0005, 0002, 0008, 0009)](#bucket-2--hiểu-câu-hỏi-tính-toán-đúng-so-sánh--tìm-bất-thường)
   - [Bucket 3 — Chống AI bịa số, Minh bạch bằng chứng, Bảo mật & Đánh giá (ADR 0003, 0010, 0007, 0011)](#bucket-3--chống-ai-bịa-số-minh-bạch-bằng-chứng-bảo-mật--đánh-giá)
   - [Bucket 4 — Đóng gói gọn gàng & Dễ thay thế công nghệ (ADR 0014, 0006, 0012)](#bucket-4--đóng-gói-gọn-gàng--dễ-thay-thế-công-nghệ)
4. [Phần 4 — Hướng Dẫn Chạy Demo Đầy Đủ (Backend + Frontend) & Kiểm Thử](#phần-4--hướng-dẫn-chạy-demo-đầy-đủ-backend--frontend--kiểm-thử)

---

## Phần 1 — Hệ Thống Hoạt Động Như Thế Nào? (Dễ Hiểu Cho Người Mới)

### 1.1 Vì sao không thể chỉ lấy ChatGPT trả lời chuyện tiền bạc?
Hãy tưởng tượng bạn thuê một **Nhà văn rất thông minh** (đó chính là các mô hình ngôn ngữ lớn — **LLM** như GPT, Gemini hay Qwen). Nhà văn này đọc hiểu tiếng Việt cực kỳ giỏi, viết câu trả lời tự nhiên và lịch sự, nhưng lại có **2 điểm yếu chí mạng**:
1. **Không thấy sao kê của bạn:** Tự thân AI không biết hôm qua bạn ăn phở hết bao nhiêu tiền.
2. **Rất tệ môn toán & hay "đoán mò":** Bên trong AI không có máy tính bỏ túi — nó chỉ đoán chữ nào *nghe hợp lý*. Nếu bạn đưa 300 hóa đơn và bảo nó cộng tổng, nó rất dễ cộng sai lệch vài trăm nghìn đồng mà vẫn nói giọng rất tự tin. *(Trong AI, lỗi tự bịa ra con số/sự thật sai gọi là **ảo giác — Hallucination**).*

### 1.2 Cách BudgetBot giải quyết: Ẩn dụ "Văn phòng kế toán 5 người"
Thay vì để một mình AI tự mò mẫm, hệ thống RAG (`pfm_rag`) bên trong `budgetbot-aws` vận hành như một **văn phòng 5 người** phối hợp nhịp nhàng mỗi khi bạn nhắn tin hỏi:

> Ví dụ hôm nay là tháng 11/2026 và bạn hỏi: *"Tháng trước tôi đi cf với ăn uống hết bao nhiêu?"*

```mermaid
flowchart TD
    U["Người dùng nhắn tin trên React Web:\n'Tháng trước tôi đi cf với ăn uống hết bao nhiêu?'"] --> R["1. LỄ TÂN (VietnameseNormalizer)\nDịch 'tháng trước' -> 01/10..31/10/2026\nDịch 'cf', 'ăn uống' -> danh mục 'Food'"]
    R --> A["2. KẾ TOÁN BẤM MÁY TÍNH (SQL Database)\nCộng chính xác 100% từ bảng transactions\n+ Đọc thêm Hạn mức ngân sách (Budget Caps)"]
    R --> L["3. THỦ THƯ (ChromaDB Vector Store)\nTìm các 'thẻ tóm tắt tháng' theo Ý NGHĨA\n(không phụ thuộc đúng từng chữ)"]
    A --> W["4. NHÀ VĂN AI (LLM qua LangChain)\nNhận sẵn số liệu đúng + thẻ tóm tắt\nChỉ viết câu trả lời tiếng Việt tự nhiên"]
    L --> W
    W --> E{"5. BIÊN TẬP VIÊN KIỂM TOÁN\n(FaithfulnessVerifier)\nMọi con số AI viết có khớp sổ Kế toán?"}
    E -->|"Khớp 100%"| OUT["Trả về giao diện Chat.jsx:\n• Câu trả lời AI\n• Huy hiệu 'Đã xác thực SQL'\n• Bảng giao dịch gốc làm bằng chứng"]
    E -->|"Lệch số (bắt viết lại tối đa 2 lần)"| W
    E -->|"Vẫn sai sau khi sửa"| FB["Bỏ bản nháp của AI\nThay bằng bảng tổng kết SQL chuẩn 100%"] --> OUT
```

1. **Lễ tân (`VietnameseNormalizer`):** Dịch câu hỏi đời thường thành lệnh rõ ràng cho máy (`Tháng 10/2026`, danh mục `Food`, ý định tra cứu số liệu).
2. **Kế toán cầm máy tính (SQL — PostgreSQL / SQLite):** Đếm và cộng trực tiếp trên các giao dịch thật lưu trong cơ sở dữ liệu. **Không bao giờ tính sai.**
3. **Thủ thư tìm theo ý nghĩa (ChromaDB Vector Store):** Từ lúc bạn nạp sao kê, hệ thống đã viết sẵn những "thẻ tóm tắt tháng" ngắn gọn và lưu bằng mã ý nghĩa (**vector/embedding**). Thủ thư bốc đúng thẻ liên quan nhất để cung cấp bối cảnh (ví dụ món nào đắt nhất, chiếm bao nhiêu phần trăm).
4. **Nhà văn AI (LLM):** Nhận sẵn tờ giấy số liệu từ Kế toán + thẻ tóm tắt từ Thủ thư, chỉ việc diễn đạt thành câu trả lời dễ nghe.
5. **Biên tập viên kiểm toán (`FaithfulnessVerifier`):** Soi từng con số trong bản nháp trước khi gửi ra màn hình. Nếu AI lỡ viết nhầm số, Biên tập viên bắt viết lại; nếu vẫn cố chấp sai thì **gạch bỏ bản nháp** và đưa thẳng số liệu gốc của Kế toán cho người dùng.

### 1.3 Hai trụ cột NLP và RAG phối hợp ra sao trong `budgetbot-aws`?
Ứng dụng `budgetbot-aws` kết hợp hoàn chỉnh 2 phần của nhóm:
* **Smart Input (NLP — phân loại giao dịch đầu vào):** Khi người dùng tải file sao kê CSV/Excel/PDF hoặc gõ nhanh `"Ăn xôi 50k"`, mô hình NLP (`TF-IDF + Linear SVC` trong `src/nlp/`) tự đoán danh mục thuộc 1 trong **10 danh mục chuẩn** (`Food`, `Transport`, `Shopping`, `Utilities`, `Entertainment`, `Health`, `Subscriptions`, `Income`, `Transfer`, `Other`) kèm độ tin cậy (`high` / `medium` / `low`). Giao dịch độ tin cậy thấp sẽ hiện lên Modal để con người duyệt tay (*Human-in-the-loop*).
* **Smart Insight (RAG — `pfm_rag` phân tích & hỏi đáp):** Nhận dữ liệu giao dịch đã phân loại sạch từ cùng cơ sở dữ liệu, lập chỉ mục tóm tắt vào ChromaDB, trả lời câu hỏi chi tiêu có dẫn chứng, phát hiện khoản chi đột biến và đưa ra khuyến nghị ngân sách ở trang Coach.

---

## Phần 2 — Chúng Ta Đã Làm Gì Khi Tích Hợp Vào `budgetbot-aws`?

Trước khi tích hợp, `pfm_rag` là một thư viện chạy độc lập (dùng bảng SQL riêng với số tiền không dấu và 8 danh mục tiếng Việt), còn `budgetbot-aws` là ứng dụng web hoàn chỉnh (React + FastAPI + PostgreSQL/SQLite + NLP + JWT Auth + Hạn mức ngân sách + 10 danh mục tiếng Anh PascalCase).

Dưới đây là **7 việc quan trọng chúng ta đã thực hiện** để ghép hai hệ thống thành một khối thống nhất mà không làm vỡ bất kỳ tính năng cũ nào:

```mermaid
flowchart LR
    subgraph FE["Frontend React (frontend-react)"]
        CHAT["Chat.jsx\n• Bong bóng chat AI\n• Badge 'Đã xác thực SQL'\n• Bảng 'Dữ liệu tham khảo'"]
        TX["Transactions / Upload /\nReviewModal / Limits / Coach"]
    end

    subgraph BE["Backend FastAPI (budgetbot-aws/src)"]
        API["app.py & handlers.py\nJWT Auth + 6 điểm Hook Sync\n+ /chat, /coach, /rag/anomalies, /rag/reindex"]
        NLP["src/nlp/\nPhân loại 10 danh mục\n(TF-IDF + Linear SVC)"]
        STORE["userstore (PostgreSQL / SQLite)\nBảng transactions duy nhất\n(số tiền có dấu -/+)"]
        CAPS["caps.py\nHạn mức ngân sách"]
        SVC["src/rag/service.py\nBudgetBotRAGService"]
        BRIDGE["src/rag/db_adapter.py\nBudgetBotDatabaseAdapter"]
    end

    subgraph RAG["Module Lõi pfm_rag"]
        ENG["BudgetRAGEngine\nNormalizer (taxonomy='budgetbot')\n+ Dual-Path + Verifier + Anomaly"]
        CHROMA["ChromaDB\n(_data/chromadb)"]
        LLM["LangChainLLMProvider\n(Unsloth Studio / OpenAI / Gemini / Ollama)"]
    end

    FE -->|"JWT Token"| API
    API --> NLP
    API --> STORE
    API -->|"Sync tự động sau mọi CRUD"| SVC
    SVC --> ENG
    ENG --> BRIDGE --> STORE
    ENG --> CAPS
    ENG --> CHROMA
    ENG --> LLM
```

### Việc 1: Xây cầu nối dữ liệu — Dùng chung 1 bảng SQL duy nhất (`src/rag/db_adapter.py`)
* **Thử thách:** `budgetbot-aws` lưu giao dịch trong `userstore` với số tiền **có dấu** (chi là số âm `-150000`, thu là số dương `+20000000`), cột ngày tên là `txn_date` và danh mục là 10 khóa PascalCase (`Food`, `Transport`...). Trong khi đó, `pfm_rag` mong đợi `amount >= 0` kèm cờ `is_income = True/False`.
* **Cách làm:** Tạo lớp `BudgetBotDatabaseAdapter` ([db_adapter.py](../../src/rag/db_adapter.py)) bọc trực tiếp lên `PostgresUserStore` và `SQLiteUserStore`.
  * **Không tạo bảng trùng lặp:** RAG đọc thẳng bảng `transactions` gốc của app (chỉ có 1 nguồn dữ liệu duy nhất — *Single Source of Truth*).
  * **Tự động phiên dịch 2 chiều:** Biến `-150000` thành `(amount=150000, is_income=False)` khi RAG tính toán, và đổi ngược lại thành `-150000` khi trả `evidence_transactions` về cho giao diện React hiển thị màu đỏ/xanh đúng chuẩn.

### Việc 2: Đồng bộ từ điển 10 danh mục song ngữ Việt–Anh (`pfm_rag/normalizer.py`)
* **Thử thách:** Người dùng Việt Nam gõ *"ăn uống"*, *"cf"*, *"grab"*, *"netflix"*, *"tiền điện"*, hoặc gõ tiếng Anh *"Subscriptions"*, *"Food"*, nhưng trong DB của `budgetbot-aws` lại lưu bằng 10 tên chuẩn tiếng Anh: `Food`, `Transport`, `Shopping`, `Utilities`, `Entertainment`, `Health`, `Subscriptions`, `Income`, `Transfer`, `Other`.
* **Cách làm:** Nâng cấp `VietnameseNormalizer` hỗ trợ chế độ `taxonomy="budgetbot"` ([normalizer.py:103-170](../../pfm_rag/normalizer.py#L103-L170)), ánh xạ toàn bộ từ lóng có dấu, không dấu và tiếng Anh sang đúng 10 khóa chuẩn. Đồng thời xử lý riêng danh mục `Income` để khi hỏi *"Tổng thu nhập tháng 3"* hệ thống lọc đúng các khoản thu thay vì khoản chi.

### Việc 3: Tạo dịch vụ trung tâm `BudgetBotRAGService` & Tích hợp LangChain đa nhà cung cấp (`src/rag/service.py`, `src/config.py`, `src/adapters/factory.py`)
* Tạo `BudgetBotRAGService` ([service.py](../../src/rag/service.py)) và hàm khởi tạo `factory.make_rag(userstore)` ([factory.py:44-49](../../src/adapters/factory.py#L44-L49)), điều khiển qua biến môi trường trong [config.py](../../src/config.py) và [.env.example](../../.env.example).
* **Tích hợp `LangChainLLMProvider`** ([providers.py:355-757](../../pfm_rag/adapters/providers.py#L355-L757)): Cho phép cắm linh hoạt **Unsloth Studio** (server AI chạy local/LAN, tự dò model đang bật qua `GET /v1/models` và tự cắt bỏ thẻ suy luận `<think>...</think>`), **OpenAI**, **Google Gemini**, **Ollama**, hoặc **Mock** khi test offline.
* **Tự động lập chỉ mục cho người dùng cũ (Lazy Backfill):** Với những tài khoản đã có sẵn dữ liệu trong DB trước khi bật RAG, `ensure_user_indexed()` + `has_user_chunks()` tự động tạo chunk ChromaDB ở lần hỏi đầu tiên.
* **Đưa Hạn mức ngân sách (`budget_caps`) vào bộ não RAG:** Truyền callback `_safe_get_caps` từ `src/adapters/caps.py` vào `BudgetRAGEngine` ([engine.py:531-566](../../pfm_rag/engine.py#L531-L566)), giúp AI biết người dùng đã xài bao nhiêu `%` hạn mức và còn dư hay đã vượt mức bao nhiêu tiền.

### Việc 4: Gắn đồng bộ gia tăng tự động vào cả 6 luồng thay đổi giao dịch (`src/app.py`, `src/handlers.py`)
Mọi thao tác thêm, sửa, xóa giao dịch trong `budgetbot-aws` đều tự động cập nhật ChromaDB ngay lập tức (nhưng được bọc `_safe_sync_periods` để nếu Vector DB gặp sự cố tạm thời cũng không làm hỏng việc lưu tiền của người dùng):
1. `POST /upload` → `sync_after_batch()` cho các giao dịch độ tin cậy cao lưu tự động.
2. `POST /transactions` → `sync_after_create()`.
3. `POST /transactions/batch` (sau khi người dùng duyệt tay trên Review Modal) → `sync_after_batch()`.
4. `PUT /transactions/{id}` (sửa danh mục, ngày, số tiền) → `sync_after_update(before, after)` cập nhật cả tháng/danh mục cũ lẫn mới.
5. `DELETE /transactions/{id}` → `sync_after_delete(before)`.
6. `POST /chat/transaction` (nhập/sửa/xóa giao dịch bằng câu chat tự nhiên) → tự động gọi `sync_after_create` / `sync_after_update` / `sync_after_delete`.

### Việc 5: Nâng cấp `/chat`, `/coach` & Mở thêm các Endpoint RAG (`src/app.py`, `src/handlers.py`)
* `POST /chat`: Chuyển sang chạy qua `rag_service.chat()` (trả về `reply`, `evidence_transactions`, `metrics`, `verification_status`, `faithfulness_score`, `execution_trace`); bắt lỗi nhà cung cấp AI (`ProviderError`) trả mã HTTP `502` rõ ràng.
* `GET /coach`: Nâng cấp qua `rag_service.generate_coach_insights()` — kết hợp số liệu tháng hiện tại, tháng trước, hạn mức ngân sách và cảnh báo bất thường, yêu cầu LLM trả JSON đúng chuẩn Pydantic (`CoachOutputModel`) và có sẵn bộ sinh lời khuyên tất định (`_build_deterministic_coach`) phòng hờ khi LLM lỗi.
* `GET /rag/anomalies?period=YYYY-MM`: Endpoint mới trả về danh sách khoản chi đột biến theo Z-score (bảo vệ bằng JWT).
* `POST /rag/reindex`: Endpoint mới cho phép tái tạo toàn bộ chỉ mục vector của tài khoản hiện tại.
* `GET /health`: Hiển thị thêm trạng thái `rag` (`enabled`, `llm_mode`, `llm_framework`, `llm_provider`, `embedding_mode`, `chroma_dir`).

### Việc 6: Hiển thị Huy hiệu kiểm định & Bảng bằng chứng trên giao diện React (`Chat.jsx`, `LanguageContext.jsx`)
* Cập nhật [Chat.jsx](../../frontend-react/src/pages/Chat.jsx) và [LanguageContext.jsx](../../frontend-react/src/context/LanguageContext.jsx) để hiển thị ngay dưới mỗi câu trả lời của bot:
  * **Huy hiệu độ tin cậy (Verification Badge):**
    * Xanh lá — *Đã xác thực SQL* (`passed`) + `% Độ trung thực`.
    * Xanh dương — *Đã tự hiệu chỉnh* (`corrected`).
    * Vàng cam — *Đối soát trực tiếp SQL* (`failed` — đã kích hoạt bản tóm tắt an toàn).
  * **Bảng xổ xuống *"Dữ liệu tham khảo (N giao dịch)"*:** Hiển thị rõ `Ngày`, `Nội dung`, `Danh mục`, `Số tiền` (màu xanh cho khoản thu, màu đỏ cho khoản chi) giúp người dùng tự đối chiếu ngay lập tức.

### Việc 7: Xây dựng bộ kiểm thử tích hợp & Đánh giá chuẩn 10 danh mục (`tests/test_rag_integration.py`, `eval_rag.py`, `sample_data/eval_rag.json`)
* [test_rag_integration.py](../../tests/test_rag_integration.py): Kiểm thử xuyên suốt từ `/register`, `/login`, `/upload`, `/chat` (Việt & Anh), CRUD giao dịch, `/chat/transaction`, lazy backfill, budget caps, cô lập User A/User B, `/rag/anomalies`, `/coach`, `/rag/reindex`, LangChain JSON có cấu trúc cho đến lỗi `502`.
* [eval_rag.py](../../eval_rag.py) & [eval_rag.json](../../sample_data/eval_rag.json): Bộ đánh giá 20 kịch bản bao phủ đủ 10 danh mục chuẩn của `budgetbot-aws`, xuất thẳng bảng Markdown và LaTeX cho báo cáo khóa luận.

### Bảng tổng hợp các tập tin đã thêm / chỉnh sửa khi tích hợp

| Tập tin trong `budgetbot-aws` | Trạng thái | Vai trò |
| :--- | :---: | :--- |
| [src/rag/db_adapter.py](../../src/rag/db_adapter.py) | Mới | Cầu nối `BudgetBotDatabaseAdapter` bọc `userstore` (đổi dấu tiền & 10 danh mục). |
| [src/rag/service.py](../../src/rag/service.py) | Mới | `BudgetBotRAGService` điều phối chat, coach, anomalies, lazy backfill, incremental sync. |
| [src/rag/__init__.py](../../src/rag/__init__.py) | Mới | Xuất công khai `BudgetBotDatabaseAdapter` và `BudgetBotRAGService`. |
| [src/config.py](../../src/config.py) & [.env.example](../../.env.example) | Sửa | Thêm cấu hình RAG, ChromaDB, LangChain, Unsloth Studio, Gemini, Ollama, Embedding. |
| [src/adapters/factory.py](../../src/adapters/factory.py) | Sửa | Thêm `make_rag(userstore)` khởi tạo RAG theo `RAG_ENABLED`. |
| [src/app.py](../../src/app.py) & [src/handlers.py](../../src/handlers.py) | Sửa | Nối 6 hook sync, chuyển `/chat` & `/coach` qua RAG, thêm `/rag/anomalies`, `/rag/reindex`, `/health`. |
| [frontend-react/src/pages/Chat.jsx](../../frontend-react/src/pages/Chat.jsx) & [LanguageContext.jsx](../../frontend-react/src/context/LanguageContext.jsx) | Sửa | Hiển thị Badge xác thực SQL, điểm Faithfulness và bảng xổ xuống giao dịch dẫn chứng song ngữ. |
| [tests/test_rag_integration.py](../../tests/test_rag_integration.py), [conftest.py](../../tests/conftest.py), [test_smoke.py](../../tests/test_smoke.py) | Mới / Sửa | Kiểm thử tích hợp toàn luồng RAG + FastAPI + UserStore. |
| [eval_rag.py](../../eval_rag.py) & [sample_data/eval_rag.json](../../sample_data/eval_rag.json) | Mới | Script chạy benchmark 20 câu hỏi chuẩn 10 danh mục + xuất bảng Markdown/LaTeX. |
| [requirements.txt](../../requirements.txt) | Sửa | Bổ sung `chromadb`, `openai`, `langchain-core`, `langchain-openai` và hướng dẫn cài `pfm_rag`. |

---

## Phần 3 — Giải Thích 4 Nhóm Tính Năng (4 Buckets) & Toàn Bộ 15 ADR

Trước hết, **ADR (Architecture Decision Record)** chỉ đơn giản là một *tờ ghi chú thiết kế* nói rằng: *"Chúng tôi gặp vấn đề X, cách làm thông thường bị lỗi ở điểm Y, nên chúng tôi chọn xây tính năng Z để giải quyết."*

Thay vì cố học thuộc lòng 15 cái tên kỹ thuật rời rạc, hãy gom toàn bộ 15 ADR vào **4 nhóm (4 Buckets)** cực kỳ dễ nhớ:

1. **Bucket 1 — Tổ chức & làm sạch dữ liệu chi tiêu** (`ADR 0013`, `0001`, `0004`, `0015`)
2. **Bucket 2 — Hiểu câu hỏi, tính toán đúng, so sánh & tìm bất thường** (`ADR 0005`, `0002`, `0008`, `0009`)
3. **Bucket 3 — Chống AI bịa số, minh bạch bằng chứng, bảo mật & đo lường** (`ADR 0003`, `0010`, `0007`, `0011`)
4. **Bucket 4 — Đóng gói gọn gàng & dễ thay thế công nghệ** (`ADR 0014`, `0006`, `0012`)

---

### Bucket 1 — Tổ chức & Làm sạch dữ liệu chi tiêu

Hãy theo dõi câu chuyện nhỏ của bạn **An** khi tải lên 4 dòng giao dịch tháng 5/2026 vào `budgetbot-aws`:

| Ngày | Số tiền (`budgetbot-aws`) | Danh mục | Nội dung |
| :--- | :---: | :--- | :--- |
| `2026-05-01` | `+22.000.000` | `Income` | Lương công ty tháng 5 |
| `2026-05-05` | `-50.000` | `Food` | Bún bò Huế |
| `2026-05-15` | `-850.000` | `Food` | Nhà hàng Hải sản Bé Mặn |
| `2026-05-25` | `-1.000.000` | `Other` | Mừng đám cưới bạn |

#### 1. ADR 0013 — Lược đồ giao dịch chuẩn & Nhập sao kê CSV
> *Tài liệu gốc: [0013-canonical-transaction-schema-and-csv-ingestion.md](./adr/0013-canonical-transaction-schema-and-csv-ingestion.md)*

* **Vấn đề:** Sao kê từ mỗi ngân hàng mỗi kiểu (Vietcombank ghi `"Số tiền ghi nợ"`, Techcombank ghi `"Debit"`, Excel dính ký tự ẩn BOM, tiền viết `15.000.000` hay `15,000,000`), còn trong `budgetbot-aws` lại lưu số tiền có dấu âm/dương.
* **Cách thường làm & Nhược điểm:** Viết code đọc kiểu rời rạc từng nơi rất dễ lỗi (biến `100.000` thành `100.0` hoặc sập khi đọc file ngân hàng khác).
* **Cách hệ thống làm:** Mọi giao dịch đều được quy về **một tấm thẻ chuẩn duy nhất (`Transaction`)** gồm đúng các trường cố định (`id`, `user_id`, `date`, `amount`, `category`, `description`, `is_income`, `metadata`). Trong `pfm_rag` có sẵn `BankCSVImporter`; khi tích hợp vào `budgetbot-aws`, `BudgetBotDatabaseAdapter.row_to_transaction()` tự đổi `-850000` thành `(amount=850000, is_income=False)` và `+22000000` thành `(amount=22000000, is_income=True)`.
* **Cải tiến:** Mọi tầng phía sau chỉ cần hiểu đúng **1 khuôn mẫu duy nhất**, không bao giờ bị vỡ vì khác định dạng ngân hàng hay dấu âm/dương.

#### 2. ADR 0001 — Thẻ tóm tắt tổng hợp theo tháng (Structured Aggregated Chunking)
> *Tài liệu gốc: [0001-structured-aggregated-chunking.md](./adr/0001-structured-aggregated-chunking.md)*

* **Giải thích "Chunking" cho người mới:** Trước khi đưa dữ liệu vào kho tìm kiếm AI (ChromaDB), máy phải chia dữ liệu thành các đoạn văn bản ngắn gọi là **chunk**.
* **Cách thường làm & Nhược điểm:** RAG thông thường cắt nhỏ theo số ký tự hoặc nhúng từng dòng hóa đơn rời rạc. Nếu bạn có 500 hóa đơn mà tìm kiếm chỉ lấy ra 4 dòng ngẫu nhiên đưa cho AI, AI sẽ mù hoàn toàn về tổng chi cả tháng và kho vector phình to gấp hàng chục lần.
* **Cách hệ thống làm:** `AggregationEngine` gom 4 dòng của An theo tháng `2026-05` rồi viết sẵn **3 tấm thẻ tóm tắt** gắn địa chỉ cố định lưu vào ChromaDB:
  1. Thẻ Tổng quan (`an:2026-05:overview`): *"Tổng thu 22.000.000 VNĐ, Tổng chi 1.900.000 VNĐ, Tiết kiệm 20.100.000 VNĐ (91,4%). Cơ cấu: Other 1.000.000 VNĐ (52,6%), Food 900.000 VNĐ (47,4%)."*
  2. Thẻ `Food` (`an:2026-05:food`): *"2 giao dịch, tổng 900.000 VNĐ, trung bình 450.000 VNĐ, lớn nhất 850.000 VNĐ (Nhà hàng Hải sản Bé Mặn)."*
  3. Thẻ `Other` (`an:2026-05:other`): *"1 giao dịch, tổng 1.000.000 VNĐ (Mừng đám cưới bạn)."*
* **Cải tiến:** 500 giao dịch rút gọn còn ~15–20 thẻ siêu giàu thông tin, mọi thẻ đều mang sẵn bức tranh số liệu chính xác của cả tháng.

#### 3. ADR 0004 — Chỉ viết lại đúng thẻ bị thay đổi (Incremental Re-indexing)
> *Tài liệu gốc: [0004-incremental-event-driven-reindexing.md](./adr/0004-incremental-event-driven-reindexing.md)*

* **Vấn đề:** An đã dùng app suốt 2 năm (có 150 thẻ tóm tắt). Hôm nay An mua thêm 1 ly cà phê 45.000 VNĐ (`Food`, tháng 5/2026).
* **Cách thường làm & Nhược điểm:** Xóa sạch cả 150 thẻ của 2 năm rồi tạo lại từ đầu — vừa chậm, vừa tốn tiền gọi API embedding cho 23 tháng cũ không hề thay đổi.
* **Cách hệ thống làm:** Nhờ các địa chỉ thẻ ở ADR 0001, `BudgetBotRAGService` (`sync_after_create`, `sync_after_batch`, `sync_after_delete`) chỉ gọi `reindex_period` cho **đúng 2 thẻ**: `an:2026-05:overview` và `an:2026-05:food`. Thẻ `Other` và toàn bộ 23 tháng trước **không đụng tới**. Nếu xóa giao dịch cuối cùng của một danh mục, thẻ rỗng đó tự động bị xóa khỏi ChromaDB.
* **Cải tiến:** Cập nhật dưới 1 giây, tiết kiệm tối đa chi phí và không bao giờ để sót thẻ rác.

#### 4. ADR 0015 — Chuông báo khi người dùng sửa danh mục (Category Correction Hook)
> *Tài liệu gốc: [0015-smart-input-category-correction-hook.md](./adr/0015-smart-input-category-correction-hook.md)*

* **Vấn đề:** Mô hình NLP lúc đầu xếp `"Mừng đám cưới bạn"` (`1.000.000 VNĐ`) vào `Other`. An vào màn hình Giao dịch bấm sửa sang `Entertainment`.
* **Cách thường làm & Nhược điểm:** App chỉ sửa cột `category` trong SQL mà quên cập nhật ChromaDB. Kết quả là biểu đồ báo `Entertainment = 1.000.000`, nhưng hỏi chatbot thì AI vẫn đọc thẻ `Other` cũ!
* **Cách hệ thống làm:** Khi API `PUT /transactions/{id}` (hoặc sửa qua chat `/chat/transaction`) chạy, `budgetbot-aws` bấm chuông gọi `rag_service.sync_after_update(user_id, before, after)`:
  1. Thấy `an:2026-05:other` không còn giao dịch nào → **xóa ngay thẻ `Other` cũ**.
  2. Tạo thẻ mới `an:2026-05:entertainment` (`1.000.000 VNĐ`).
  3. Cập nhật lại thẻ `an:2026-05:overview`.
  4. Không hề động tới `Food` hay các tháng khác!
* **Cải tiến:** Nối khít **Smart Input (NLP)** với **Smart Insight (RAG)** theo thời gian thực, dữ liệu giữa biểu đồ và chatbot luôn khớp 100%.

> **Tóm tắt Bucket 1:** **ADR 0013** dọn sạch hóa đơn vào khuôn chuẩn → **ADR 0001** gom thành các thẻ tóm tắt tháng/danh mục → **ADR 0004** chỉ sửa đúng thẻ thay đổi khi thêm/xóa → **ADR 0015** dọn thẻ cũ và cập nhật thẻ mới ngay khi người dùng sửa danh mục.

---

### Bucket 2 — Hiểu câu hỏi, Tính toán đúng, So sánh & Tìm bất thường

#### 5. ADR 0005 — Bộ phiên dịch thời gian & từ lóng tiếng Việt (Vietnamese Normalizer)
> *Tài liệu gốc: [0005-vietnamese-temporal-and-category-normalizer.md](./adr/0005-vietnamese-temporal-and-category-normalizer.md)*

* **Vấn đề:** Người dùng đời thường không gõ `txn_date >= '2026-04-01' AND category = 'Food'`. Họ hỏi: *"Tháng trước đi cf hết bao nhiêu?"*, *"2 tháng gần nhất ăn uống thế nào?"*, *"Quý 2/2026 tiền điện hết mấy triệu?"*.
* **Cách thường làm & Nhược điểm:** Đưa nguyên chữ *"tháng trước"* vào tìm kiếm vector sẽ gây **lẫn lộn thời gian (temporal leakage)** — bốc nhầm hóa đơn của tháng khác; còn từ lóng *"cf"*, *"trà sữa"*, *"đổ xăng"* lại không khớp với chữ `Food` hay `Transport` trong DB.
* **Cách hệ thống làm:** `VietnameseNormalizer(taxonomy="budgetbot")` đứng ngay cửa vào, dùng đồng hồ thực để đổi:
  * Mốc thời gian: `"hôm nay/qua"`, `"tuần này/trước"`, `"tháng này/trước"`, `"t5/2026"`, `"quý 2/2026"`, `"năm 2026"`, `"2 tháng gần nhất"` (`LAST-2M` hoặc tách từng tháng nếu hỏi xu hướng).
  * Từ lóng Việt–Anh: Hơn 100 từ khóa quen thuộc (`"cf"`, `"highlands"`, `"grab"`, `"shopee"`, `"netflix"`, `"nhà thuốc"`, `"chuyển khoản"`, `"lương"`...) → ánh xạ thẳng về 10 danh mục chuẩn của `budgetbot-aws` để lọc cứng trong SQL và ChromaDB.
* **Cải tiến:** Không bao giờ lấy nhầm tháng, hiểu mượt cả tiếng Việt có dấu, không dấu lẫn tiếng Anh.

#### 6. ADR 0002 — Kiến trúc Lai 2 Nhánh (SQL Tất định + Vector Ngữ nghĩa)
> *Tài liệu gốc: [0002-dual-path-deterministic-and-semantic-hybrid.md](./adr/0002-dual-path-deterministic-and-semantic-hybrid.md)*

* **Vấn đề:** Hỏi chuyện tiền bạc vừa cần **cộng trừ chuẩn từng đồng**, vừa cần **hiểu bối cảnh và tư vấn tự nhiên**.
* **Cách thường làm & Nhược điểm:**
  * *Thuần Vector RAG:* Bắt AI tự nhẩm cộng tiền → hay cộng sai.
  * *Thuần Text-to-SQL:* Bắt AI tự viết câu lệnh SQL → rất hay lỗi cú pháp với tiếng Việt lóng và không biết tư vấn chi tiêu.
* **Cách hệ thống làm:** `BudgetRAGEngine` chạy **2 nhánh song song**:
  * **Nhánh A (SQL tất định):** Gọi `BudgetBotDatabaseAdapter.compute_period_metrics()` tính chính xác `total_expense`, `total_income`, `net_savings`, `average_expense`, `max_expense`, `category_breakdown`, cộng thêm tình trạng **Hạn mức ngân sách (`budget_caps`)**.
  * **Nhánh B (Vector ChromaDB):** Lấy các thẻ tóm tắt liên quan để hiểu câu chuyện chi tiêu.
  * Sau đó ghép cả hai vào prompt để LLM chỉ làm nhiệm vụ *giải thích bằng ngôn ngữ tự nhiên*.
* **Cải tiến:** Độ chính xác tính toán **100%** như máy tính bỏ túi, kết hợp sự linh hoạt tự nhiên của AI.

#### 7. ADR 0008 — Luồng Phân tích So sánh Đa kỳ (Comparative Multi-Period Flow)
> *Tài liệu gốc: [0008-comparative-multi-period-analysis-flow.md](./adr/0008-comparative-multi-period-analysis-flow.md)*

* **Vấn đề:** Câu hỏi rất hay gặp: *"So sánh chi tiêu tháng 5/2026 với tháng 4/2026, tôi tiêu tăng hay giảm bao nhiêu phần trăm?"* hoặc *"Xu hướng chi ăn uống 3 tháng gần nhất?"*.
* **Cách thường làm & Nhược điểm:** Nhét văn bản 2–3 tháng vào một chỗ rồi bắt AI tự lấy tháng 5 trừ tháng 4 và tự chia phần trăm → AI rất hay nhầm dấu âm/dương hoặc tính sai phần trăm.
* **Cách hệ thống làm:** Khi phát hiện từ khóa so sánh (`"so với"`, `"tăng"`, `"giảm"`, `"xu hướng"`) hoặc từ 2 mốc thời gian trở lên, `_build_comparative_context` chạy vòng lặp tính SQL riêng cho **từng kỳ (2 đến N kỳ)**, tự tính `difference_amount`, `percentage_change` và `periods_summary` bằng Python rồi mới đưa kết quả chuẩn cho AI diễn đạt.
* **Cải tiến:** **0% sai số** khi tính chênh lệch tuyệt đối và phần trăm tăng/giảm qua nhiều tháng hoặc nhiều quý.

#### 8. ADR 0009 — Phát hiện Chi tiêu Bất thường bằng Thống kê (Anomaly Detection)
> *Tài liệu gốc: [0009-statistical-anomaly-detection.md](./adr/0009-statistical-anomaly-detection.md)*

* **Vấn đề:** Khi người dùng hỏi *"Tháng này có khoản chi nào bất thường không?"* hoặc xem trang Coach: một bữa ăn `850.000 VNĐ` là rất bất thường nếu cơm trưa hàng ngày chỉ `50.000 VNĐ`, nhưng tiền thuê nhà `3.500.000 VNĐ` thì lại bình thường.
* **Cách thường làm & Nhược điểm:** Hỏi AI *"Món nào trông bất thường?"* khiến AI đoán cảm tính (thường chỉ bừa tiền nhà vì số tiền to nhất) và bỏ sót các khoản chi bất thường ở đầu tháng.
* **Cách hệ thống làm:** `AnomalyDetector` nhóm giao dịch **theo từng danh mục**, tính mức trung bình ($\mu$) và độ lệch chuẩn ($\sigma$) trên **toàn bộ giao dịch trong kỳ**, rồi tính điểm $Z = (x - \mu) / \sigma$. Khoản nào vượt ngưỡng $2.0\sigma$ (hoặc với nhóm ít hơn 3 giao dịch: chiếm $\ge 50\%$ tổng nhóm và $> 500.000\text{ VNĐ}$) sẽ bị gắn cờ tự động. Trong `budgetbot-aws`, kết quả này được dùng ở cả `/chat`, `/rag/anomalies` và trang `/coach`.
* **Cải tiến:** Đánh giá khách quan theo thói quen riêng của từng người và từng danh mục, có công thức toán học rõ ràng để giải thích trước hội đồng.

> **Tóm tắt Bucket 2:** **ADR 0005** dịch tiếng Việt đời thường thành bộ lọc cứng → **ADR 0002** dùng SQL tính toán + Vector lấy ngữ cảnh → **ADR 0008** tự tính chênh lệch đa kỳ không để AI tự trừ → **ADR 0009** dùng thống kê Z-score bắt các khoản chi đột biến theo từng danh mục.

---

### Bucket 3 — Chống AI bịa số, Minh bạch bằng chứng, Bảo mật & Đánh giá

#### 9. ADR 0003 — Bằng chứng cấp giao dịch đính kèm (Evidence Payload)
> *Tài liệu gốc: [0003-transaction-level-evidence-payload.md](./adr/0003-transaction-level-evidence-payload.md)*

* **Vấn đề:** Các app tài chính AI hiện nay thường chỉ trả lời một dòng chữ trơn; người dùng không biết con số đó được cộng từ những khoản nào nên không dám tin.
* **Cách thường làm & Nhược điểm:** API chỉ trả `{"reply": "..."}`. Người dùng muốn kiểm tra phải tắt khung chat rồi tự mở danh sách giao dịch để cộng lại bằng tay.
* **Cách hệ thống làm:** `BudgetResponse` (và API `POST /chat` của `budgetbot-aws`) luôn đính kèm mảng `evidence_transactions` chứa chính xác các giao dịch gốc (ngày, mô tả, danh mục, số tiền). Trên giao diện [Chat.jsx](../../frontend-react/src/pages/Chat.jsx), mục xổ xuống **"Dữ liệu tham khảo (N giao dịch)"** hiển thị ngay bảng đối soát bên dưới câu trả lời.
* **Cải tiến:** Minh bạch 100%, người dùng bấm một cú là kiểm chứng được ngay từng đồng.

#### 10. ADR 0010 — Cổng kiểm định độ trung thực hậu sinh (Faithfulness Verification Gate)
> *Tài liệu gốc: [0010-faithfulness-verification-gate.md](./adr/0010-faithfulness-verification-gate.md)*

* **Vấn đề:** Kể cả khi ta đưa sẵn số đúng cho AI, đôi khi AI vẫn lỡ miệng viết nhầm hoặc làm tròn sai một con số (ví dụ SQL là `2.850.000` mà AI gõ nhầm `3.200.000`).
* **Cách thường làm & Nhược điểm:** Chỉ dặn trong prompt *"Đừng bịa số nhé"* rồi gửi thẳng câu trả lời ra màn hình mà không kiểm tra lại.
* **Cách hệ thống làm:** Trước khi câu trả lời được gửi đi, `FaithfulnessVerifier` thực hiện 3 lớp bảo vệ:
  1. **Quét mọi con số** trong bản nháp (nhận diện `2.850.000`, `2,850,000`, `850k`, `2.5tr`, `17.93%` và thông minh bỏ qua ngày tháng như `15/05/2026` hay năm `2026` để không bắt oan).
  2. **So khớp với sổ Kế toán:** Kiểm tra từng con số với `metrics` SQL (gồm cả hạn mức `budget_caps`, độ lệch âm/dương, tỷ lệ %) và `evidence_transactions`.
  3. **Tự sửa & Chốt chặn cuối:** Nếu phát hiện số không có thật, hệ thống báo đúng con số bị sai và bắt AI viết lại (tối đa 2 lần → huy hiệu *Đã tự hiệu chỉnh*). Nếu AI vẫn cố viết sai, hệ thống **gạch bỏ hoàn toàn bản nháp** và thay bằng bảng tổng hợp SQL xác thực 100% (huy hiệu *Đối soát trực tiếp SQL*, lưu lại bản bị loại vào `execution_trace["rejected_draft"]`).
* **Cải tiến:** Đảm bảo **không một con số bịa đặt nào** lọt được ra giao diện người dùng, bảo vệ vững chắc mục tiêu khóa luận ($\text{Faithfulness} \ge 80\%$).

#### 11. ADR 0007 — Cô lập dữ liệu đa người dùng (Multi-User Isolation)
> *Tài liệu gốc: [0007-multi-user-vector-isolation.md](./adr/0007-multi-user-vector-isolation.md)*

* **Vấn đề:** Sao kê tài chính là dữ liệu riêng tư tuyệt đối (theo Nghị định 13/2023/ND-CP). Nếu User A đăng nhập mà AI lại đọc nhầm thẻ tóm tắt chi tiêu của User B thì là lỗi bảo mật nghiêm trọng.
* **Cách thường làm & Nhược điểm:** Lưu chung mọi người vào một kho ChromaDB và chỉ lọc `user_id` nếu người gọi nhớ truyền vào.
* **Cách hệ thống làm:** Trong `budgetbot-aws`, mọi API đều xác thực **JWT** để lấy `user_id` thật của người đang đăng nhập; mọi truy vấn SQL đều khóa `WHERE user_id = ...`; và trong `ChromaVectorAdapter`, mọi thao tác ghi/đọc/xóa đều **bắt buộc** truyền `user_id` và tự động khóa cứng `where={"user_id": user_id}` (không thể bỏ qua).
* **Cải tiến:** Mỗi người dùng như có một "tủ khóa riêng biệt" ở cả SQL lẫn Vector DB — đã được chứng minh bằng test tự động giữa `userA` và `userB` trong [test_rag_integration.py](../../tests/test_rag_integration.py).

#### 12. ADR 0011 — Bộ công cụ đánh giá định lượng tích hợp (Evaluation & RAGAS Harness)
> *Tài liệu gốc: [0011-built-in-ragas-evaluation-harness.md](./adr/0011-built-in-ragas-evaluation-harness.md)*

* **Vấn đề:** Khi bảo vệ khóa luận, bạn không thể chỉ nói *"em thấy hệ thống trả lời khá đúng"* — hội đồng cần các chỉ số khoa học tái lập được: **Faithfulness** (Độ trung thực), **Context Precision** (Độ chính xác ngữ cảnh), và **Context Recall** (Độ bao phủ ngữ cảnh).
* **Cách thường làm & Nhược điểm:** Chạy thử tay vài câu lẻ tẻ, không có bộ đáp án chuẩn, mỗi lần sửa code lại mất công tính lại bảng báo cáo.
* **Cách hệ thống làm:** Xây dựng sẵn `EvaluationRunner` (trong `pfm_rag`) và tích hợp thẳng script [eval_rag.py](../../eval_rag.py) + bộ 20 kịch bản chuẩn 10 danh mục [eval_rag.json](../../sample_data/eval_rag.json) ngay trong `budgetbot-aws`. Hỗ trợ chạy kiểm định tất định lẫn **RAGAS** (`--ragas`), và tự động xuất bảng **Markdown (`--markdown`)** / **LaTeX (`--latex`)** dán thẳng vào báo cáo khóa luận.
* **Cải tiến:** Một câu lệnh tái lập toàn bộ thực nghiệm và xuất bảng chuẩn học thuật trong vài giây.

> **Tóm tắt Bucket 3:** **ADR 0003** đưa giao dịch gốc làm bằng chứng ngay trên UI → **ADR 0010** soi và chặn mọi con số AI bịa ra → **ADR 0007** khóa chặt dữ liệu từng người dùng không thể rò rỉ → **ADR 0011** đo điểm chất lượng khoa học và xuất bảng báo cáo tự động.

---

### Bucket 4 — Đóng gói gọn gàng & Dễ thay thế công nghệ

#### 13. ADR 0014 — "Chiếc điều khiển từ xa" cấp cao (`BudgetRAGEngine`)
> *Tài liệu gốc: [0014-high-level-facade-api.md](./adr/0014-high-level-facade-api.md)*

* **Vấn đề:** Bên trong RAG có tới 6–7 bộ phận (normalizer, SQL, aggregator, ChromaDB, anomaly, LLM, verifier). Nếu ứng dụng web phải tự nối từng dây một sẽ cực kỳ rối và dễ sai.
* **Cách thường làm & Nhược điểm:** Sao chép hàng chục dòng code kết nối rườm rà vào từng route FastAPI.
* **Cách hệ thống làm:** Gói gọn toàn bộ vào một lớp duy nhất `BudgetRAGEngine` (và `BudgetBotRAGService` trong `budgetbot-aws`) giống như chiếc điều khiển TV chỉ có vài nút chính: `ask()` / `chat()`, `detect_anomalies()`, `reindex_period()`, `reindex_user()`.
* **Cải tiến:** Code bên trong `src/app.py` và `src/handlers.py` sạch sẽ, ngắn gọn, dễ bảo trì và dễ kiểm thử.

#### 14. ADR 0006 — Đóng gói tách rời & Các "ổ cắm" lưu trữ (Adapters)
> *Tài liệu gốc: [0006-decoupled-module-packaging-and-adapters.md](./adr/0006-decoupled-module-packaging-and-adapters.md)*

* **Vấn đề:** Mỗi môi trường dùng một CSDL khác nhau (chạy test dùng SQLite trên RAM, chạy máy cá nhân dùng SQLite file, chạy thực tế dùng PostgreSQL).
* **Cách thường làm & Nhược điểm:** Viết cứng câu lệnh cho một loại CSDL duy nhất — khi muốn ghép vào `budgetbot-aws` sẽ phải đập đi viết lại gần hết.
* **Cách hệ thống làm:** Định nghĩa các khuôn "ổ cắm" chuẩn (`DatabaseAdapter`, `VectorStoreAdapter`). Nhờ đúng thiết kế này mà khi tích hợp vào `budgetbot-aws`, ta **không phải sửa lõi RAG** — chỉ cần viết thêm 1 file cầu nối `BudgetBotDatabaseAdapter` cắm vào `userstore` sẵn có (chạy được cả PostgreSQL lẫn SQLite) là toàn bộ hệ thống chạy ngay lập tức!
* **Cải tiến:** Đạt đúng mục tiêu "cắm là chạy" (*plug-and-play*), tái sử dụng nguyên vẹn hạ tầng DB và JWT sẵn có của `budgetbot-aws`.

#### 15. ADR 0012 — Đa nhà cung cấp AI & Chế độ chạy Offline / Local
> *Tài liệu gốc: [0012-model-provider-defaults-and-pluggable-fallback.md](./adr/0012-model-provider-defaults-and-pluggable-fallback.md)*

* **Vấn đề:** Nếu phụ thuộc cứng vào một API trả phí duy nhất (như OpenAI) thì không thể chạy hoàn toàn trên máy cá nhân (local/on-premise), tốn chi phí khi chạy test tự động, và gặp rủi ro khi đổi model.
* **Cách thường làm & Nhược điểm:** Gọi trực tiếp một hãng AI cố định, không chạy được khi mất mạng hoặc hết credit.
* **Cách hệ thống làm:** Thông qua `LLMProvider` (đã mở rộng với `LangChainLLMProvider`) và `EmbeddingProvider`, chỉ cần chỉnh file `.env` trong `budgetbot-aws` để chuyển mượt mà giữa:
  * **Local/LAN AI server:** Unsloth Studio / Ollama / LM Studio (tự nhận diện model đang load, không tốn phí API, giữ dữ liệu hoàn toàn nội bộ).
  * **Cloud AI:** OpenAI (`gpt-4o-mini`) hoặc Google Gemini (`gemini-2.0-flash`).
  * **Local Vietnamese Embedding:** `SentenceTransformerEmbeddingProvider` (`bkai-foundation-models/vietnamese-bi-encoder`).
  * **Chế độ Mock:** Dùng cho `pytest` chạy tự động trong 1–2 giây không cần mạng (và có thể khóa tắt bằng `RAG_ALLOW_MOCK=false` khi triển khai thật).
* **Cải tiến:** Linh hoạt tuyệt đối cho cả môi trường phát triển, thuyết trình offline không phụ thuộc Wi-Fi phòng hội đồng, lẫn triển khai cloud thực tế.

> **Tóm tắt Bucket 4:** **ADR 0014** tạo bộ nút bấm điều khiển đơn giản → **ADR 0006** dùng kiến trúc ổ cắm giúp ghép thẳng vào PostgreSQL/SQLite của `budgetbot-aws` không cần viết lại lõi → **ADR 0012** cho phép thay nóng mô hình AI (Unsloth Studio / OpenAI / Gemini / Ollama / Local Embeddings) chỉ bằng file `.env`.

---

## Phần 4 — Hướng Dẫn Chạy Demo Đầy Đủ (Backend + Frontend) & Kiểm Thử

Để chạy demo trọn vẹn giao diện Web (React) kết nối với Backend (FastAPI + NLP + RAG + ChromaDB), bạn cần mở **2 cửa sổ terminal song song** (1 cửa sổ chạy Backend, 1 cửa sổ chạy Frontend).

### 4.1 Yêu cầu chuẩn bị trên máy
* **Python 3.10+** (khuyến nghị Python 3.12).
* **Node.js 18+** (đi kèm `npm`) để chạy giao diện React/Vite.
* *(Tùy chọn)* **Docker Desktop** nếu muốn chạy cơ sở dữ liệu **PostgreSQL 15**; nếu không có Docker, bạn có thể đổi sang **SQLite** chỉ bằng 1 dòng trong `.env`.

---

### 4.2 Bước 1 — Cấu hình môi trường (`.env`)

Từ thư mục gốc `budgetbot-aws`, tạo file `.env` từ file mẫu [.env.example](../../.env.example):

```powershell
cd D:\GradThesis\budgetbot-aws
Copy-Item .env.example .env
```

Mở file `.env` và chọn cấu hình phù hợp:

#### A. Cơ sở dữ liệu (PostgreSQL 15 — Mặc định)
Hệ thống mặc định chạy **PostgreSQL 15** (`USERSTORE_BACKEND=postgres`):
```env
USERSTORE_BACKEND=postgres
USERSTORE_POSTGRES_URL=postgresql://postgres:postgres@localhost:5432/budgetbot
```
1. Khởi động PostgreSQL bằng Docker (tự chạy migration tạo bảng & tài khoản mẫu `demo` / `password123`):
   ```powershell
   docker compose up -d
   ```
   *(Nếu dùng PostgreSQL cài trực tiếp không qua Docker, tạo database `budgetbot` rồi chạy `.\.venv\Scripts\python.exe scripts/migrate.py`.)*
2. *(Tùy chọn)* Nếu trước đó bạn đã có dữ liệu trong `_data/transactions.db` (SQLite) và muốn chuyển toàn bộ sang PostgreSQL mà không bị trùng lặp:
   ```powershell
   .\.venv\Scripts\python.exe scripts/migrate_sqlite_to_postgres.py
   ```
*(Ghi chú: SQLite chỉ cần dùng cho bộ test offline `pytest`, hoặc khi muốn chạy tạm không có PostgreSQL bằng cách đặt `USERSTORE_BACKEND=sqlite`.)*

#### B. Chọn Bộ phân loại NLP (`AI_BACKEND`)
* `AI_BACKEND=nlp_ml`: Dùng mô hình NLP đã huấn luyện (`TF-IDF + Linear SVC`) — **khuyên dùng khi demo khóa luận**.
* `AI_BACKEND=local`: Dùng bộ luật từ khóa nhẹ nếu muốn test nhanh.

#### C. Chọn Nhà cung cấp AI cho RAG (LLM & Embedding)

| Chế độ demo | Cấu hình trong `.env` | Khi nào nên dùng |
| :--- | :--- | :--- |
| **1. Unsloth Studio / Server LAN (OpenAI-compatible)** | `RAG_ENABLED=true`<br>`PFM_RAG_LLM_PROVIDER=langchain`<br>`PFM_RAG_LLM_BASE_URL=http://<ip>:<port>/v1`<br>`PFM_RAG_LLM_MODEL=` *(để trống để tự nhận model đang chạy)*<br>`PFM_RAG_EMBEDDING_BASE_URL=http://<ip>:<port>/v1` | Demo chạy mô hình nội bộ không tốn phí API, không phụ thuộc Internet ngoài. |
| **2. OpenAI Cloud** | `RAG_ENABLED=true`<br>`PFM_RAG_LLM_PROVIDER=langchain`<br>`OPENAI_API_KEY=sk-...` | Demo trực tuyến mượt, câu trả lời tiếng Việt tự nhiên nhất (`gpt-4o-mini` + `text-embedding-3-small`). |
| **3. Google Gemini** | `RAG_ENABLED=true`<br>`PFM_RAG_LLM_PROVIDER=gemini`<br>`GEMINI_API_KEY=...`<br>`PFM_RAG_EMBEDDING_PROVIDER=local` | Dùng Gemini miễn phí/rẻ kèm embedding tiếng Việt offline (`vietnamese-bi-encoder`). |
| **4. Ollama (chạy Local)** | `RAG_ENABLED=true`<br>`PFM_RAG_LLM_PROVIDER=ollama`<br>`OLLAMA_BASE_URL=http://localhost:11434`<br>`PFM_RAG_LLM_MODEL=qwen2.5:7b`<br>`PFM_RAG_EMBEDDING_PROVIDER=local` | Chạy 100% offline trên máy cá nhân có GPU/RAM đủ mạnh. |
| **5. Chế độ Mock (không cần API key)** | `RAG_ENABLED=true`<br>`RAG_ALLOW_MOCK=true`<br>*(để trống các khóa API/Base URL)* | Kiểm tra nhanh luồng UI, bảng số liệu SQL & bằng chứng giao dịch mà không cần mạng. |

*(Lưu ý: Khi dùng Gemini/Ollama hoặc Local Embedding lần đầu, cài thêm gói tùy chọn nếu chưa có: `pip install langchain-google-genai`, `pip install langchain-ollama`, hoặc `pip install sentence-transformers`.)*

---

### 4.3 Bước 2 — Khởi chạy Backend (Terminal 1)

```powershell
cd D:\GradThesis\budgetbot-aws

# Tạo môi trường ảo (chỉ cần làm 1 lần đầu)
python -m venv .venv

# Kích hoạt .venv và cài thư viện (pfm_rag đã nằm sẵn trong repo)
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt

# Khởi động FastAPI server ở cổng 8000
uvicorn src.app:app --reload --host 0.0.0.0 --port 8000
```

Kiểm tra nhanh Backend đã sẵn sàng chưa bằng cách mở trình duyệt:
* **Health Check:** `http://localhost:8000/health` → kiểm tra trường `"rag": { "enabled": true, "llm_mode": "live" | "mock", ... }`.
* **Swagger API Docs (test trực tiếp các API):** `http://localhost:8000/docs`.

---

### 4.4 Bước 3 — Khởi chạy Frontend React (Terminal 2)

Mở một cửa sổ PowerShell mới:

```powershell
cd D:\GradThesis\budgetbot-aws\frontend-react

# Tạo file .env trỏ về Backend (mặc định VITE_API_BASE=http://localhost:8000)
Copy-Item .env.example .env

# Cài gói JavaScript (chỉ cần làm 1 lần đầu)
npm install

# Khởi động giao diện Web (Vite Dev Server ở cổng 5173)
npm run dev
```

Sau khi chạy xong, mở trình duyệt tại **`http://localhost:5173`**.

---

### 4.5 Bước 4 — Kịch bản Demo trực tiếp End-to-End (5 phút trước hội đồng)

1. **Đăng nhập / Đăng ký:**
   * Nếu chạy **PostgreSQL (`docker compose up -d`)**, có sẵn tài khoản mẫu: username **`demo`**, mật khẩu **`password123`** (đã cài sẵn 3 hạn mức ngân sách mẫu cho `Food`, `Transport`, `Entertainment`).
   * Nếu chạy **SQLite**, bấm **Đăng ký (Register)** để tạo tài khoản mới trong 5 giây.
2. **Nạp sao kê & Minh họa Smart Input (NLP + HITL):**
   * Bấm tải file sao kê mẫu [bank_statement_q2_2026.csv](../../sample_data/bank_statement_q2_2026.csv) (hoặc [test_manual_review.csv](../../sample_data/test_manual_review.csv) để hiện Modal duyệt tay cho các giao dịch độ tin cậy thấp).
   * Giao dịch được NLP tự phân loại 10 danh mục, lưu vào SQL và đồng bộ gia tăng vào ChromaDB.
3. **Xem Dashboard & Hạn mức (`Overview` & `Limits`):**
   * Quan sát biểu đồ thu/chi và thiết lập/chỉnh sửa hạn mức ngân sách (ví dụ đặt `Food = 3.000.000 VNĐ`).
4. **Trò chuyện với trợ lý RAG trên trang `Chat` (4 câu hỏi ghi điểm):**
   * **Hỏi đơn kỳ + từ lóng tiếng Việt:** *"Tháng 05/2026 tôi ăn uống và cf hết bao nhiêu?"*
     → Chỉ vào huy hiệu **Đã xác thực SQL** (`Faithfulness: 100%`) và bấm xổ bảng **"Dữ liệu tham khảo"** để thấy từng giao dịch gốc làm bằng chứng.
   * **Hỏi so sánh đa kỳ:** *"So sánh chi tiêu tháng 05/2026 với tháng 04/2026, tôi tiêu tăng hay giảm bao nhiêu phần trăm?"*
     → Cho thấy chênh lệch tiền và `%` tính toán chính xác tuyệt đối từ SQL.
   * **Minh họa cập nhật tức thì (ADR 0004 & 0015):** Thử gõ trực tiếp ở chế độ nhập giao dịch (*"Ăn bún bò 60k ngày 2026-05-28"*) hoặc sửa danh mục 1 giao dịch trong trang **Transactions**, rồi quay lại **Chat** hỏi lại câu ăn uống tháng 5 → tổng tiền tăng đúng `60.000 VNĐ` ngay lập tức!
   * **Phát hiện bất thường & Tư vấn (`Chat` & `Coach`):** Hỏi *"Tháng 05/2026 có khoản chi nào bất thường không?"* và chuyển sang trang **Coach** để xem khuyến nghị tiết kiệm + gợi ý hạn mức.

---

### 4.6 Khắc phục nhanh các lỗi thường gặp khi chạy Demo

| Triệu chứng | Nguyên nhân & Cách xử lý nhanh |
| :--- | :--- |
| Frontend báo lỗi kết nối API / không đăng nhập được | Kiểm tra Terminal 1 xem Backend đã chạy ở `http://localhost:8000` chưa và file `frontend-react/.env` có đúng `VITE_API_BASE=http://localhost:8000` chưa. |
| Backend báo lỗi kết nối PostgreSQL (`connection refused`) | Chưa bật Docker Postgres (`docker compose up -d`), hoặc đổi nhanh `USERSTORE_BACKEND=sqlite` trong `.env` để chạy không cần Docker. |
| Chatbot trả lời câu mẫu cố định (không giống AI thật) | Kiểm tra `http://localhost:8000/health`: nếu `"llm_mode": "mock"`, hãy điền `PFM_RAG_LLM_BASE_URL` / `OPENAI_API_KEY` / `GEMINI_API_KEY` trong `.env` rồi khởi động lại Backend. |
| Cổng `8000` hoặc `5173` bị chiếm | Đổi cổng Backend `--port 8001` (và cập nhật `VITE_API_BASE=http://localhost:8001`), hoặc tắt tiến trình cũ đang chạy. |

---

### 4.7 Các lệnh chạy kiểm thử & đánh giá định lượng

```powershell
cd D:\GradThesis\budgetbot-aws

# Chạy toàn bộ test suite (NLP + CRUD + Auth + pfm_rag + RAG integration)
.\.venv\Scripts\pytest.exe -v tests/

# Chỉ chạy riêng kiểm thử tích hợp RAG + FastAPI + UserStore
.\.venv\Scripts\pytest.exe -v tests/test_rag_integration.py

# Chạy benchmark đánh giá 20 câu hỏi trên 10 danh mục (chế độ Mock nhanh)
.\.venv\Scripts\python.exe eval_rag.py --mock

# Chạy benchmark với LLM thật (theo .env) và xuất bảng Markdown + LaTeX cho báo cáo khóa luận
.\.venv\Scripts\python.exe eval_rag.py --markdown rag_eval_report.md --latex rag_eval_table.tex

# Tùy chọn chấm điểm bằng RAGAS LLM-as-judge
.\.venv\Scripts\python.exe eval_rag.py --ragas
```
