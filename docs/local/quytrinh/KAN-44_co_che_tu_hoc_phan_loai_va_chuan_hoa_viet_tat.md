# Báo Cáo Quy Trình Thực Hiện Task KAN-44

> **Ticket:** KAN-44  
> **Tiêu đề:** `[NLP & Fullstack] Cơ chế tự học theo người dùng (Personal Correction Memory) & Chuẩn hóa từ viết tắt tiếng Việt`  
> **Trạng thái:** Hoàn thành (Done)  
> **Ngày cập nhật:** 28/11/2026  
> **Task Note:** [03_task_note_nlp_tu_hoc_va_viet_tat.md](../03_task_note_nlp_tu_hoc_va_viet_tat.md)  
> **Mã nguồn chỉnh sửa:** [`src/nlp/preprocessor.py`](../../../src/nlp/preprocessor.py), [`src/nlp/predictor.py`](../../../src/nlp/predictor.py), [`src/adapters/ai.py`](../../../src/adapters/ai.py), [`src/adapters/userstore.py`](../../../src/adapters/userstore.py), [`src/handlers.py`](../../../src/handlers.py), [`src/app.py`](../../../src/app.py), [`frontend-react/src/pages/Transactions.jsx`](../../../frontend-react/src/pages/Transactions.jsx), [`frontend-react/src/components/ReviewModal.jsx`](../../../frontend-react/src/components/ReviewModal.jsx)  
> **Kiểm thử tự động:** [`tests/test_nlp_user_learning.py`](../../../tests/test_nlp_user_learning.py) (77/77 tests passed)

---

## 1. Phân Tích Nguyên Nhân Gốc & Mục Tiêu Chỉnh Sửa

### 1.1. Hiện tượng trước khi chỉnh sửa
1. Khi người dùng nhập mô tả `"uống cf hết 13k"` (hoặc `"uống cf"`), hàm `predict_transaction()` trả về `Entertainment` với xác suất `0.2411` (`confidence_level: "low"`):
   - Từ viết tắt `"cf"` không có trong từ điển TF-IDF đã train và chưa có trong `FOOD_INTENT_PATTERN` / `FALLBACK_KEYWORDS["Food"]`.
   - Từ `"uống"` tồn tại trong vocabulary nhưng không đủ ngữ cảnh ẩm thực nên mô hình Logistic Regression dự đoán xác suất phân tán thấp.
2. Khi người dùng sửa giao dịch trên màn hình **Giao dịch** thành `Food` (Ăn uống):
   - `PUT /transactions/{transaction_id}` chỉ cập nhật bản ghi trong bảng `transactions`, không lưu phản hồi cho lần phân loại sau.
   - Modal sửa trong `Transactions.jsx` giữ nguyên `editingTxn.confidence || 'high'`, làm giao dịch đã sửa vẫn hiển thị badge độ tin cậy **Thấp**.

### 1.2. Mục tiêu giải pháp
- **Mục tiêu 1 (Học tức thì theo người dùng — Personal Correction Memory):** Ghi nhận mỗi lần người dùng sửa danh mục (qua UI CRUD, Chatbot, hoặc Review Modal) vào bảng `user_category_overrides` theo `user_id` để các giao dịch tương tự về sau tự động áp dụng đúng danh mục với `confidence: "high"` và `engine: "user_memory"`.
- **Mục tiêu 2 (Chuẩn hóa viết tắt ngay từ bước tiền xử lý):** Mở rộng viết tắt tiếng Việt phổ biến (`cf`, `ts`, `bm`, `ck`, `ktx`, `bv`, `dt`/`đt`) trước khi tách từ (`pyvi`) và đồng bộ từ khóa/intent `Food` để nhận diện đúng ngay từ lần đầu.
- **Mục tiêu 3 (Đồng bộ UI/UX độ tin cậy):** Nâng `confidence` lên `high` (`user_confirmed`) khi người dùng chủ động chỉnh sửa hoặc xác nhận danh mục.

---

## 2. Sơ Đồ Kiến Trúc & Luồng Tự Học

```mermaid
flowchart TD
    Input["Người dùng nhập giao dịch\n(UI / Chat / Upload CSV)"] --> Lookup["1. Tra cứu user_category_overrides\n(theo user_id + normalize_override_key)"]
    Lookup -->|Khớp quy tắc đã dạy| MemHit["Trả về category đã học\nconfidence = high, engine = user_memory"]
    Lookup -->|Chưa có quy tắc| Pre["2. Tiền xử lý (preprocessor.py)\nChuẩn hóa NFC, lọc mã NH, expand_abbreviations"]
    Pre --> NLP["3. Dự đoán NLP / Heuristic\n(FOOD_INTENT_PATTERN, TF-IDF + Classifier)"]
    NLP --> SaveTxn["Lưu giao dịch vào DB"]

    SaveTxn --> UserEdit{"Người dùng có sửa danh mục?\n(Edit UI / Chat Edit / ReviewModal)"}
    UserEdit -->|Có| Upsert["Lưu vào user_category_overrides\n& cập nhật confidence = high, engine = user_confirmed"]
    Upsert --> Lookup
```

---

## 3. Chi Tiết Thay Đổi Kỹ Thuật

### 3.1. Module Tiền Xử Lý & Dự Đoán NLP (`src/nlp/`, `src/adapters/ai.py`)
- **[`src/nlp/preprocessor.py`](../../../src/nlp/preprocessor.py):**
  - Thêm bảng ánh xạ `ABBREVIATION_MAP` và hàm `expand_abbreviations(text)` chạy theo ranh giới từ (`(?<!\w)...(?!\w)`) trong `preprocess()` trước bước tách từ `pyvi` (`cf` → `cà phê`, `caphe` → `cà phê`, `ts` → `trà sữa`, `bm` → `bánh mì`, `ck` → `chuyển khoản`, `ktx` → `ký túc xá`, `bv` → `bệnh viện`, `đt`/`dt` → `điện thoại`).
  - Thêm hàm `normalize_override_key(text)` để chuẩn hóa mô tả thành khóa tra cứu ổn định (bỏ token số tiền dạng `13k`/`50000đ`, chuẩn hóa viết tắt, bỏ dấu tiếng Việt, rút gọn khoảng trắng; trả rỗng nếu là mã giao dịch vô nghĩa như `FT...`).
- **[`src/nlp/predictor.py`](../../../src/nlp/predictor.py) & [`src/adapters/ai.py`](../../../src/adapters/ai.py):**
  - Bổ sung `cà phê|ca phe|cafe|coffee|cf|caphe` vào `FOOD_INTENT_PATTERN`, `FALLBACK_KEYWORDS["Food"]` và `LocalAI.KEYWORDS["Food"]`.

### 3.2. Tầng Lưu Trữ Bộ Nhớ Sửa Sai (`src/adapters/userstore.py`)
- Bổ sung bảng `user_category_overrides` trong cả `PostgresUserStore` và `SQLiteUserStore` (cùng hỗ trợ `OVERRIDE#<norm_key>` trên `DynamoDBUserStore` và mixin mặc định `_DefaultOverrideMixin` cho `DocumentDBUserStore` / `MySQLUserStore`):
  - Cột chính: `id`, `user_id`, `normalized_desc`, `raw_description`, `original_category`, `corrected_category`, `hit_count`, `created_at`, `updated_at`, ràng buộc duy nhất `UNIQUE(user_id, normalized_desc)`.
  - Các phương thức chuẩn: `save_category_override()`, `lookup_category_override()`, `list_category_overrides()`, `delete_category_override()`.

### 3.3. Tích Hợp Luồng API & Business Logic (`src/handlers.py`, `src/app.py`)
- **[`src/handlers.py`](../../../src/handlers.py):**
  - Thêm `categorize_for_user(user_id, description, amount, date, ai_client, userstore)`: ưu tiên kiểm tra `lookup_category_override()` trước khi gọi `ai_client.categorize()`.
  - Thêm `record_category_feedback(...)` và tích hợp vào `handle_upload()` (dùng `categorize_for_user`) và `handle_chat_transaction()` (dùng `categorize_for_user` khi thêm/sửa mô tả, gọi `record_category_feedback` khi user đổi danh mục qua chat).
- **[`src/app.py`](../../../src/app.py):**
  - `POST /transactions`: gọi `handlers.categorize_for_user(...)`.
  - `PUT /transactions/{transaction_id}`: đọc giao dịch cũ trước khi cập nhật; nếu `category` thay đổi thì đặt `confidence = "high"`, `engine = "user_confirmed"` và lưu vào `user_category_overrides`.
  - `POST /transactions/batch`: nhận trường tùy chọn `original_category` trên `TransactionRequest`; nếu khác `category` sau duyệt thì lưu vào bộ nhớ sửa sai.
  - Bổ sung endpoint quản lý quy tắc đã học: `GET /nlp/overrides` và `DELETE /nlp/overrides/{override_id}` (yêu cầu JWT).

### 3.4. Giao Diện Frontend (`frontend-react/src/`)
- **[`frontend-react/src/pages/Transactions.jsx`](../../../frontend-react/src/pages/Transactions.jsx):**
  - Lưu `originalCategory` khi mở modal chỉnh sửa; khi gửi `PUT /transactions/{id}`, đặt `confidence: 'high'` và kèm `engine: 'user_confirmed'` nếu danh mục thay đổi.
- **[`frontend-react/src/components/ReviewModal.jsx`](../../../frontend-react/src/components/ReviewModal.jsx):**
  - Lưu `originalCategory` khi người dùng đổi danh mục từng dòng trong modal và gửi `original_category` lên `POST /transactions/batch`.

---

## 4. Kết Quả Kiểm Thử & Xác Minh

### 4.1. Backend Tests (`pytest`)
Bổ sung 3 nhóm test mới trong [`tests/test_nlp_user_learning.py`](../../../tests/test_nlp_user_learning.py):
1. Chuẩn hóa viết tắt `cf`/`ts` và dự đoán đúng `"uống cf"`, `"uống cf hết 13k"`, `"cf sáng 25k"` → `Food` (`high`).
2. Luồng tự học qua `POST /transactions` → `PUT /transactions/{id}` → `POST /transactions`, xác minh `engine == "user_memory"`, `confidence == "high"`, cô lập theo `user_id`, và `GET`/`DELETE /nlp/overrides`.
3. Luồng tự học qua `POST /chat/transaction` (sửa danh mục bằng chat) và `POST /transactions/batch` (duyệt từ Review Modal).

```powershell
.\.venv\Scripts\python.exe -m pytest tests
======================= 77 passed, 3 warnings in 18.00s =======================
```

### 4.2. Frontend Production Build (`vite build`)
```powershell
npm run build
✓ 912 modules transformed.
✓ built in 1.21s
```
