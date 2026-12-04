# Thiết kế ERD & Báo cáo Đồng bộ Cơ sở Dữ liệu Web (BudgetBot)

Tài liệu này tổng hợp mô hình **ERD (Logical & Physical Data Model)** chuẩn cho ứng dụng Web **BudgetBot** (**React + FastAPI + PostgreSQL 15 / SQLite fallback + ChromaDB RAG**).  
*(Phạm vi đã loại bỏ hoàn toàn hạ tầng AWS DynamoDB / S3 / Lambda để tập trung vào phiên bản Web & Local Server).*

---

## 1. Báo cáo những gì đã đồng bộ trong mã nguồn

### 1.1. File [001_init_schema.sql](../database/migrations/001_init_schema.sql) & [003_sync_constraints_and_cleanup.sql](../database/migrations/003_sync_constraints_and_cleanup.sql)
1. **Bổ sung đầy đủ 2 bảng nghiệp vụ thực tế đang dùng trong backend:**
   - **`savings_goals`** (đối chiếu từ [src/adapters/goals.py](../src/adapters/goals.py)): lưu mục tiêu tiết kiệm (`id`, `user_id`, `name`, `target_amount`, `target_months`, `monthly_required`, `created_at`), kèm index `idx_savings_goals_user_id` và các ràng buộc `CHECK (target_amount > 0)`, `CHECK (target_months >= 1)`, `CHECK (monthly_required >= 0)`.
   - **`user_category_overrides`** (đối chiếu từ [src/adapters/userstore.py](../src/adapters/userstore.py)): lưu quy tắc ghi đè phân loại AI cá nhân hóa (Human-in-the-Loop) khi người dùng sửa danh mục giao dịch, kèm ràng buộc `uq_user_category_overrides UNIQUE (user_id, normalized_desc)`, index `idx_user_category_overrides_user`, `CHECK (hit_count >= 1)` và trigger `trg_user_category_overrides_updated_at`.
2. **Bổ sung 4 ràng buộc khóa ngoại (`FOREIGN KEY`) đảm bảo toàn vẹn tham chiếu tới `users(id)`:**
   - `fk_transactions_user` (`transactions.user_id -> users.id`)
   - `fk_budget_caps_user` (`budget_caps.user_id -> users.id`)
   - `fk_savings_goals_user` (`savings_goals.user_id -> users.id`)
   - `fk_user_category_overrides_user` (`user_category_overrides.user_id -> users.id`)
3. **Chuẩn hóa kiểu dữ liệu tiền tệ:** Thống nhất `target_amount` và `monthly_required` trong `savings_goals` sang `NUMERIC(14, 2)` (đồng bộ với `transactions.amount` và `budget_caps.amount`).
4. **Dọn dữ liệu & Index trên PostgreSQL `budgetbot` (Migration 003):**
   - Xóa các bản ghi test mồ côi (`user_id` không tồn tại trong `users`: `alice`, `bob`, `carol`, `user-iso-A`) khỏi bảng `transactions` để thực thi toàn vẹn tham chiếu.
   - Xóa 3 index trùng lặp (`txn_user_date_idx`, `txn_user_cat_idx`, `idx_users_username`) trong PostgreSQL và bỏ `idx_users_username` dư thừa khỏi `001_init_schema.sql` / `userstore.py`.

### 1.2. Dọn tàn dư AWS, DB phụ & file dữ liệu cũ
- **Xóa tàn dư dữ liệu cũ trên ổ đĩa:** Đã xóa file SQLite cũ `_data/transactions.db` và 4 thư mục upload test cũ (`alice`, `bob`, `carol`, `user-iso-A` trong `_data/uploads/`). Giữ nguyên `_data/chromadb/` phục vụ RAG.
- **Loại bỏ hạ tầng & adapter AWS / DB không dùng:**
  - Đã xóa `terraform/`, `deploy.ps1`, `fast_deploy.py`, `s3_deploy.py`, `src/processor.py`, `src/adapters/userstore_dynamo_user.py`.
  - Đã dọn bỏ `DynamoDBUserStore`, `DocumentDBUserStore`, `MySQLUserStore` khỏi [src/adapters/userstore.py](../src/adapters/userstore.py); bỏ `S3Storage` khỏi [src/adapters/storage.py](../src/adapters/storage.py); bỏ `BedrockAI`, `HybridAI` khỏi [src/adapters/ai.py](../src/adapters/ai.py); bỏ nhánh DynamoDB/Textract/Mangum trong [user_repository.py](../src/adapters/user_repository.py), [caps.py](../src/adapters/caps.py), [factory.py](../src/adapters/factory.py), [handlers.py](../src/handlers.py), [config.py](../src/config.py), [app.py](../src/app.py).
  - *(Giữ lại nhánh SQLite nhẹ trong `src/adapters/` để bộ kiểm thử `pytest` tiếp tục chạy cô lập không cần DB ngoài).*

### 1.3. Các Adapter Backend (PostgreSQL & SQLite Test Fallback)
- **[src/adapters/goals.py](../src/adapters/goals.py):** Đồng bộ `_ensure_postgres_table` dùng `NUMERIC(14, 2)` và các ràng buộc `CHECK` giống `001_init_schema.sql`.
- **[src/adapters/caps.py](../src/adapters/caps.py):** Bổ sung cột `month TEXT` và cơ chế tự kiểm tra `ALTER TABLE` cho bảng `budget_caps` ở chế độ SQLite.
- **[src/adapters/user_repository.py](../src/adapters/user_repository.py):** Bổ sung cột `email TEXT UNIQUE` và `is_active INTEGER NOT NULL DEFAULT 1` (kèm `ALTER TABLE` tự động nếu cột chưa tồn tại) cho bảng `users` ở chế độ SQLite.
- **[src/adapters/userstore.py](../src/adapters/userstore.py):** Bổ sung kiểm tra tự động thêm cột `engine` và `updated_at` cho bảng `transactions` trong `SQLiteUserStore._init_schema`.

### 1.4. Kiểm thử Schema
- **[tests/test_schema_and_auth.py](../tests/test_schema_and_auth.py):** Cập nhật test để xác nhận `001_init_schema.sql` có đầy đủ 5 bảng, các index/unique constraint và cả 4 khóa ngoại trỏ về `users(id)`.

---

## 2. Những thứ cần cập nhật cho Web (Frontend & Backend Alignment)

Khi hoàn thiện các tính năng mở rộng cho bản Web (`frontend-react` + `FastAPI` + `PostgreSQL`), các hạng mục sau cần lưu ý:

1. **Bổ sung giao diện quản lý quy tắc AI cá nhân hóa (`/nlp/overrides`) trên Web:**
   - Backend ([src/app.py](../src/app.py)) và DB (`user_category_overrides`) đã hỗ trợ sẵn API `GET /nlp/overrides` và `DELETE /nlp/overrides/{id}`.
   - Trên `frontend-react` hiện chưa có màn hình/bảng hiển thị để người dùng xem hoặc xóa các quy tắc tự học khi sửa danh mục giao dịch.
2. **Đồng bộ trường `email` & `is_active` trên luồng Đăng ký / Hồ sơ Web (Nhóm B giữ lại):**
   - Bảng `users` đã có cột `email VARCHAR(255) UNIQUE` và `is_active BOOLEAN`, nhưng `RegisterRequest` ([src/app.py](../src/app.py)) và màn hình đăng ký ([frontend-react/src/pages/Register.jsx](../frontend-react/src/pages/Register.jsx)) hiện mới dùng `full_name`, `username`, `password`. Cần bổ sung input `email` / kiểm tra `is_active` khi triển khai chức năng hồ sơ hoặc khóa tài khoản.
3. **Hỗ trợ hạn mức theo từng tháng (`budget_caps.month`, Nhóm B giữ lại):**
   - Bảng `budget_caps` đã có cột `month VARCHAR(7)`, nhưng constraint hiện tại là `UNIQUE (user_id, category)` và API `/caps` ([src/adapters/caps.py](../src/adapters/caps.py)) + giao diện [frontend-react/src/pages/Limits.jsx](../frontend-react/src/pages/Limits.jsx) đang áp dụng hạn mức cố định chung cho mọi tháng. Nếu muốn đặt hạn mức riêng cho từng tháng, cần đổi constraint thành `UNIQUE (user_id, category, month)` và truyền `month` từ Web xuống API.

---

## 3. Đặc tả Thực thể & Quan hệ (5 bảng PostgreSQL)

| STT | Tên bảng | Khóa chính (PK) | Khóa ngoại (FK) | Khóa duy nhất (UK) | Vai trò nghiệp vụ |
| :---: | :--- | :--- | :--- | :--- | :--- |
| 1 | `users` | `id` (`varchar(64)`) | — | `username`, `email` | Lưu tài khoản, thông tin hồ sơ và mật khẩu băm `bcrypt` |
| 2 | `transactions` | `id` (`bigserial`) | `user_id -> users.id` | — | Lưu lịch sử thu/chi tài chính cá nhân và kết quả phân loại AI/NLP |
| 3 | `budget_caps` | `id` (`bigserial`) | `user_id -> users.id` | `(user_id, category)` | Lưu hạn mức chi tiêu tối đa theo từng danh mục |
| 4 | `savings_goals` | `id` (`varchar(64)`) | `user_id -> users.id` | — | Lưu mục tiêu tiết kiệm và số tiền cần tích lũy mỗi tháng |
| 5 | `user_category_overrides` | `id` (`bigserial`) | `user_id -> users.id` | `(user_id, normalized_desc)` | Ghi nhớ quy tắc sửa danh mục theo từng người dùng (HITL) |

**Mối quan hệ (Crow's Foot `1` – `0..N`):**
- `users` (`1`) —— (`0..N`) `transactions`
- `users` (`1`) —— (`0..N`) `budget_caps`
- `users` (`1`) —— (`0..N`) `savings_goals`
- `users` (`1`) —— (`0..N`) `user_category_overrides`

**Kho lưu trữ phụ trợ cho RAG (phi quan hệ):**
- **ChromaDB (`_data/chromadb`):** Lưu embedding và metadata của `AggregatedChunk` theo `user_id` và kỳ `YYYY-MM` ([pfm_rag/schema.py](../pfm_rag/schema.py)) phục vụ hỏi đáp RAG.

---

## 4. Mã nguồn tạo sơ đồ ERD trên draw.io

### 4.1. Logical ERD (Format bảng xanh dương đậm + đường nét đứt cho Slide/Báo cáo)
Dán vào **`Arrange` → `Insert` → `Advanced` → `PlantUML...`**:

```plantuml
@startuml
hide circle
hide empty methods
skinparam linetype ortho
skinparam shadowing false
skinparam roundcorner 0
skinparam classAttributeIconSize 0
skinparam nodesep 70
skinparam ranksep 70

<style>
classDiagram {
  class {
    BackgroundColor #F4F5F7
    LineColor #E2E8F0
    FontColor #4A5568
    FontSize 13
    header {
      BackgroundColor #2B6091
      FontColor #FFFFFF
      FontStyle bold
      FontSize 14
    }
  }
  arrow {
    LineColor #111827
    LineThickness 1.5
  }
}
</style>

entity "User" as user {
  Id [PK]
  Username
  FullName
  PasswordHash
  Email
  IsActive
  CreatedAt
  UpdatedAt
}

entity "Transaction" as txn {
  Id [PK]
  UserId [FK]
  TxnDate
  Description
  Amount
  Category
  Confidence
  Engine
  CreatedAt
  UpdatedAt
}

entity "BudgetCap" as cap {
  Id [PK]
  UserId [FK]
  Category
  Amount
  Month
  CreatedAt
  UpdatedAt
}

entity "SavingsGoal" as goal {
  Id [PK]
  UserId [FK]
  Name
  TargetAmount
  TargetMonths
  MonthlyRequired
  CreatedAt
}

entity "CategoryOverride" as ovr {
  Id [PK]
  UserId [FK]
  NormalizedDesc
  RawDescription
  OriginalCategory
  CorrectedCategory
  HitCount
  CreatedAt
  UpdatedAt
}

user ||..o{ txn
user ||..o{ cap
user ||..o{ goal
user ||..o{ ovr

@enduml
```

### 4.2. Physical ERD (SQL DDL chuẩn PostgreSQL — Import thành shape chỉnh sửa trực tiếp)
Dán vào **`Arrange` → `Insert` → `Advanced` → `SQL...`** (chọn **PostgreSQL**):

```sql
CREATE TABLE users (
    id VARCHAR(64) PRIMARY KEY,
    username VARCHAR(100) UNIQUE NOT NULL,
    full_name VARCHAR(255) NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    email VARCHAR(255) UNIQUE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE transactions (
    id BIGSERIAL PRIMARY KEY,
    user_id VARCHAR(64) NOT NULL,
    txn_date DATE NOT NULL,
    description TEXT NOT NULL,
    amount NUMERIC(14, 2) NOT NULL,
    category VARCHAR(50) NOT NULL DEFAULT 'Other',
    confidence VARCHAR(20) DEFAULT 'high',
    engine VARCHAR(50) DEFAULT 'nlp_linear_svc',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT fk_transactions_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE budget_caps (
    id BIGSERIAL PRIMARY KEY,
    user_id VARCHAR(64) NOT NULL,
    category VARCHAR(50) NOT NULL,
    amount NUMERIC(14, 2) NOT NULL,
    month VARCHAR(7),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_budget_caps_user_category UNIQUE (user_id, category),
    CONSTRAINT fk_budget_caps_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE savings_goals (
    id VARCHAR(64) PRIMARY KEY,
    user_id VARCHAR(64) NOT NULL,
    name VARCHAR(255) NOT NULL,
    target_amount NUMERIC(14, 2) NOT NULL,
    target_months INTEGER NOT NULL,
    monthly_required NUMERIC(14, 2) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT fk_savings_goals_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);

CREATE TABLE user_category_overrides (
    id BIGSERIAL PRIMARY KEY,
    user_id VARCHAR(64) NOT NULL,
    normalized_desc TEXT NOT NULL,
    raw_description TEXT NOT NULL,
    original_category VARCHAR(50),
    corrected_category VARCHAR(50) NOT NULL,
    hit_count INTEGER NOT NULL DEFAULT 1,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_user_category_overrides UNIQUE (user_id, normalized_desc),
    CONSTRAINT fk_user_category_overrides_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
);
```

### 4.3. Mermaid `erDiagram` (Dự phòng)
Dán vào **`Arrange` → `Insert` → `Advanced` → `Mermaid...`**:

```mermaid
%%{init: {'theme': 'base', 'themeVariables': { 'primaryColor': '#2B6091', 'primaryTextColor': '#FFFFFF', 'primaryBorderColor': '#E2E8F0', 'lineColor': '#111827', 'secondaryColor': '#F4F5F7', 'tertiaryColor': '#FFFFFF' }}}%%
erDiagram
    User ||..o{ Transaction : ""
    User ||..o{ BudgetCap : ""
    User ||..o{ SavingsGoal : ""
    User ||..o{ CategoryOverride : ""

    User {
        string Id PK
        string Username
        string FullName
        string PasswordHash
        string Email
        bool IsActive
        datetime CreatedAt
        datetime UpdatedAt
    }

    Transaction {
        bigint Id PK
        string UserId FK
        date TxnDate
        string Description
        decimal Amount
        string Category
        string Confidence
        string Engine
        datetime CreatedAt
        datetime UpdatedAt
    }

    BudgetCap {
        bigint Id PK
        string UserId FK
        string Category
        decimal Amount
        string Month
        datetime CreatedAt
        datetime UpdatedAt
    }

    SavingsGoal {
        string Id PK
        string UserId FK
        string Name
        decimal TargetAmount
        int TargetMonths
        decimal MonthlyRequired
        datetime CreatedAt
    }

    CategoryOverride {
        bigint Id PK
        string UserId FK
        string NormalizedDesc
        string RawDescription
        string OriginalCategory
        string CorrectedCategory
        int HitCount
        datetime CreatedAt
        datetime UpdatedAt
    }
```
