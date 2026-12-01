# BudgetBot: Plug-and-Play Personal Finance RAG Module (Smart Insight)

Module RAG phân tích tài chính cá nhân dành cho ứng dụng quản lý chi tiêu (Personal Financial Management - PFM), được xây dựng phục vụ Đề tài Khóa luận Tốt nghiệp: **"Nghiên cứu và phát triển hệ thống quản lý chi tiêu cá nhân sử dụng NLP để phân loại giao dịch và RAG để giải đáp thắc mắc"** (BudgetBot Project - VKU).

> 📚 **Tài liệu hệ thống đầy đủ (từ cơ bản đến chuyên sâu & đối chiếu 15 ADR):**
> - **English:** [`docs/DOCUMENTATION.md`](../docs/rag/DOCUMENTATION.md)
> - **Tiếng Việt:** [`docs/DOCUMENTATION.vi.md`](../docs/rag/DOCUMENTATION.vi.md)

---

## 1. Đối sánh: RAG Cơ Bản (Notebooks 06-07) vs. BudgetBot Structured PFM RAG

| Đặc tính | RAG Truyền Thống (Notebooks 06-07) | BudgetBot PFM RAG Module |
| :--- | :--- | :--- |
| **Bản chất dữ liệu** | Tài liệu văn bản dài phi cấu trúc (PDF, TXT). | Dữ liệu giao dịch có cấu trúc (ngày, số tiền, danh mục, nội dung). |
| **Chiến lược Chunking** | Phân cắt ký tự thô (`RecursiveCharacterTextSplitter`). Làm gãy ngữ cảnh hàng nghìn giao dịch. | **Aggregated Chunking**: Tiền tổng hợp theo tháng và danh mục, nhúng sẵn số liệu SQL chính xác. |
| **Khả năng tính toán số học** | LLM tự nhẩm cộng trừ trong prompt -> Rất dễ bịa đặt số liệu (Hallucination). | **Dual-Path Hybrid Logic**: Tính toán 100% bằng SQL; LLM chỉ diễn đạt văn phong và trích dẫn. |
| **Bằng chứng kiểm chứng** | Không có hoặc chỉ là đoạn văn trích dẫn mơ hồ. | **Evidence Payload**: Trả về danh sách giao dịch gốc kèm ID, ngày, số tiền để hiển thị bảng audit. |
| **Xử lý tiếng Việt** | Chỉ tìm kiếm semantic thô, không hiểu ngày tháng tương đối tiếng Việt. | **Vietnamese Normalizer**: Chuẩn hóa *"tháng trước"*, *"tuần rồi"*, *"cf"*, *"tiền trọ"* thành ISO date & category. |
| **Cập nhật dữ liệu** | Phải index lại toàn bộ vector database khi có dữ liệu mới. | **Incremental Re-indexing**: Tái lập chỉ mục các tháng bị ảnh hưởng từ DB gốc và dọn chunk rỗng. |
| **Kiểm định chất lượng** | Chỉ có prompt nhắc nhở honesty cơ bản. | **Faithfulness Verification Gate**: Tự động đối soát số liệu sau khi sinh, phản hồi lặp nếu có sai lệch. |

---

## 2. Kiến Trúc Hệ Thống (Architecture Flow)

```
User Query (Tiếng Việt) ──► [Vietnamese Normalizer]
                                  │
                  ┌───────────────┴──────────────┐
                  ▼                              ▼
      [Deterministic SQL Path]        [Semantic Vector Path (ChromaDB)]
      • Lọc theo user_id, ngày        • Multi-tenant isolated: where={"user_id": uid}
      • SUM, AVG, Min/Max, % Delta    • Top-K Category & Overview Chunks
                  │                              │
                  └───────────────┬──────────────┘
                                  ▼
                     [Prompt Context Assembly]
                     + Verified Financial Metrics
                     + Top Cited Transactions (Evidence)
                                  │
                                  ▼
                      [LLM Generation (gpt-4o-mini)]
                                  │
                                  ▼
               [Faithfulness Verification Gate (|V| / |S|)]
               ├── Passed ──► Return BudgetResponse
               └── Failed ──► Reflection Loop (Critique & Retry)
```

---

## 3. Cài Đặt và Khởi Chạy Nhanh (Quickstart)

### Cài đặt gói (khuyến nghị)
```bash
pip install -e ".[server,dev]"
```
Hoặc cài trực tiếp qua `requirements.txt`:
```bash
pip install -r requirements.txt
```

### Cấu hình biến môi trường
Sao chép `.env.example` thành `.env` và điền thông tin:
- `OPENAI_API_KEY`: API key OpenAI (bắt buộc cho chế độ live).
- `PFM_RAG_DB_PATH`: Đường dẫn file SQLite bền vững (mặc định `./data/pfm_rag.db`).
- `PFM_RAG_CHROMA_DIR`: Thư mục lưu trữ ChromaDB bền vững (mặc định `./data/chroma`).
- `PFM_RAG_ALLOW_MOCK`: Đặt `false` ở môi trường production để báo lỗi sớm nếu thiếu `OPENAI_API_KEY`.
- `PFM_RAG_API_KEY`: Khóa xác thực REST API (`X-API-Key` hoặc `Authorization: Bearer <key>`).
- `PFM_RAG_CORS_ORIGINS`: Danh sách origin được phép gọi API (phân tách bằng dấu phẩy).

### Sử dụng trong ứng dụng Python
```python
from pfm_rag import BudgetRAGEngine, BankCSVImporter
from pfm_rag.adapters import SQLiteDatabaseAdapter, ChromaVectorAdapter

# 1. Khởi tạo Engine (truyền allow_mock_fallback=False ở production)
engine = BudgetRAGEngine(db_adapter=SQLiteDatabaseAdapter("./data/pfm_rag.db"))

# 2. Đồng bộ giao dịch người dùng (từ DB hoặc file CSV sao kê)
transactions = BankCSVImporter.parse_csv(csv_content, user_id="user_123")
engine.sync_transactions("user_123", transactions)

# 3. Trò chuyện & phân tích chi tiêu (hỗ trợ lịch sử hội thoại tùy chọn)
response = engine.ask("user_123", "Tháng trước tôi tiêu bao nhiêu tiền ăn uống?")
print("Câu trả lời:", response.answer)
print("Số liệu xác thực:", response.metrics)
print("Giao dịch làm bằng chứng:", response.evidence_transactions)
```

---

## 4. Chạy Demo, Kiểm Thử và Benchmark Đánh Giá

### Trò chuyện tương tác trực tiếp qua Terminal (Interactive Console):
```bash
python examples/interactive_cli.py
```
*Tự động nạp dữ liệu mẫu đa kỳ 3 tháng (`sample_transactions_2026.csv`), cho phép gõ câu hỏi tiếng Việt tự do, xem câu trả lời kèm bảng đối soát số liệu SQL, bằng chứng giao dịch gốc và tỷ lệ Faithfulness.*

### Chạy kịch bản Demo tự động:
```bash
python examples/demo.py
```

### Chạy kiểm thử tự động:
```bash
pytest
# hoặc
python tests/test_pfm_rag.py
```

### Chạy bộ đánh giá định lượng Khóa luận:
```bash
python -m pfm_rag.evaluation.runner
```
*(Lưu ý: Đặt `OPENAI_API_KEY` để đánh giá độ trung thực thực tế với LLM thay vì `MockLLMProvider`.)*

---

## 5. Tích hợp REST API (FastAPI) cho Web / Mobile (React Native / Node.js)

Khởi động server REST:
```bash
uvicorn pfm_rag.server.app:app --host 0.0.0.0 --port 8000 --reload
```

Các endpoint chính (gửi kèm header `X-API-Key` hoặc `Authorization: Bearer <key>` khi đặt `PFM_RAG_API_KEY`):
* `GET /api/health`: Kiểm tra trạng thái dịch vụ, chế độ LLM/Embedding (`live`/`mock`) và bật/tắt xác thực.
* `POST /api/transactions/sync`: Đồng bộ giao dịch và tái lập chỉ mục các tháng bị ảnh hưởng.
* `POST /api/transactions/import-csv`: Nhập trực tiếp nội dung CSV sao kê ngân hàng và lập chỉ mục.
* `DELETE /api/transactions/{transaction_id}?user_id=...`: Xóa giao dịch và cập nhật lại chỉ mục.
* `POST /api/chat`: Hỏi đáp chi tiêu (hỗ trợ `history`) và nhận về `evidence_transactions` + `metrics`.
* `GET /api/anomalies?user_id=...&period=YYYY-MM`: Quét các khoản chi tiêu đột biến thống kê ($\mu + 2\sigma$).
* `POST /api/category-correction`: Hook nhận sự kiện người dùng sửa nhãn danh mục để tự động re-index và dọn chunk cũ.
