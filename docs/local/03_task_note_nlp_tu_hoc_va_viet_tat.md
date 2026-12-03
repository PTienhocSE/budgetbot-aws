# Task Note — Cơ Chế Tự Học Theo Người Dùng & Chuẩn Hóa Từ Viết Tắt (KAN-44)

> **Mã task:** KAN-44  
> **Ngày tạo:** 28/11/2026  
> **Trạng thái:** Hoàn thành (Done)  
> **Báo cáo quy trình chi tiết:** [KAN-44_co_che_tu_hoc_phan_loai_va_chuan_hoa_viet_tat.md](./quytrinh/KAN-44_co_che_tu_hoc_phan_loai_va_chuan_hoa_viet_tat.md)

---

## 1. Bối cảnh & Vấn đề phát sinh
- Khi người dùng nhập `"uống cf hết 13k"` (ý nghĩa: uống cà phê), mô hình NLP tĩnh ban đầu phân loại nhầm sang `Entertainment` với độ tin cậy `low` (`0.2411`).
- Nguyên nhân:
  1. Từ viết tắt `"cf"` chưa có trong bộ từ vựng TF-IDF đã train (`vietnamese_transactions_1000.csv`) cũng như danh sách từ khóa/intent `Food`.
  2. Khi người dùng vào trang Giao dịch sửa lại thành `Food` (Ăn uống), backend chỉ cập nhật dòng giao dịch đó trong DB (`PUT /transactions/{id}`) mà không lưu lại bài học cho những lần nhập sau.
  3. Giao diện `Transactions.jsx` khi edit giữ lại `confidence` cũ (`low`) thay vì nâng lên `high` sau khi người dùng đã tự sửa.

---

## 2. Quyết định kỹ thuật đã triển khai
1. **Personal Correction Memory (`user_category_overrides`):**
   - Lưu quy tắc sửa sai theo từng `user_id` (tránh user này làm nhiễu model của user khác), dùng key chuẩn hóa không dấu + bỏ số tiền (`normalize_override_key`).
   - Ghi nhận phản hồi ở cả 3 luồng: sửa trên UI (`PUT /transactions/{id}`), sửa qua Chatbot (`/chat/transaction`), và sửa khi duyệt sao kê (`ReviewModal` → `POST /transactions/batch`).
   - Tra cứu `user_category_overrides` trước khi gọi NLP/AI tại `categorize_for_user(...)` (trả về `confidence: "high"`, `engine: "user_memory"`).
   - Cung cấp API xem & xóa quy tắc đã học (`GET /nlp/overrides`, `DELETE /nlp/overrides/{override_id}`).
2. **Chuẩn hóa từ viết tắt tiếng Việt & Cải thiện Heuristic:**
   - Thêm `expand_abbreviations()` trong `src/nlp/preprocessor.py` (map `cf` → `cà phê`, `ts` → `trà sữa`, `bm` → `bánh mì`, `ck` → `chuyển khoản`, `ktx` → `ký túc xá`, `bv` → `bệnh viện`, `dt`/`đt` → `điện thoại`).
   - Bổ sung từ viết tắt/cụm cà phê vào `FOOD_INTENT_PATTERN` / `FALLBACK_KEYWORDS["Food"]` (`src/nlp/predictor.py`) và `LocalAI.KEYWORDS["Food"]` (`src/adapters/ai.py`).
3. **Sửa lỗi UI Độ tin cậy khi chỉnh sửa:**
   - `Transactions.jsx`: Khi người dùng lưu thay đổi trong Edit Modal, cập nhật `confidence: 'high'` (và `engine: 'user_confirmed'` khi đổi danh mục).
   - `ReviewModal.jsx`: Ghi nhận `originalCategory` để backend biết dòng nào được người dùng sửa lại và học tự động.

---

## 3. Danh sách file đã thay đổi / thêm mới
- [src/nlp/preprocessor.py](../../src/nlp/preprocessor.py)
- [src/nlp/predictor.py](../../src/nlp/predictor.py)
- [src/adapters/ai.py](../../src/adapters/ai.py)
- [src/adapters/userstore.py](../../src/adapters/userstore.py)
- [src/handlers.py](../../src/handlers.py)
- [src/app.py](../../src/app.py)
- [frontend-react/src/pages/Transactions.jsx](../../frontend-react/src/pages/Transactions.jsx)
- [frontend-react/src/components/ReviewModal.jsx](../../frontend-react/src/components/ReviewModal.jsx)
- [tests/test_nlp_user_learning.py](../../tests/test_nlp_user_learning.py)

---

## 4. Checklist nghiệm thu
- [x] `"uống cf"` / `"uống cf hết 13k"` được phân loại đúng thành `Food` (`high`).
- [x] Sửa danh mục giao dịch giúp hệ thống nhớ ngay cho các lần tạo/upload sau của cùng `user_id` (`engine: "user_memory"`).
- [x] Quy tắc sửa sai cô lập hoàn toàn giữa các `user_id`.
- [x] Độ tin cậy tự động chuyển thành `high` (Cao) sau khi người dùng sửa danh mục.
- [x] Toàn bộ `pytest tests` đạt 77/77 passed và `npm run build` thành công.

---

## 5. Ghi chú mở rộng cho tương lai (Global Model Retrain)
- Bảng `user_category_overrides` đã lưu sẵn `original_category`, `corrected_category`, `raw_description`, `hit_count`.
- Giai đoạn sau có thể bổ sung script export các mẫu có độ đồng thuận cao từ nhiều người dùng để gộp vào `sample_data/vietnamese_transactions_1000.csv` và chạy lại `src/nlp/vectorizer.py` + `src/nlp/classifier.py`.
