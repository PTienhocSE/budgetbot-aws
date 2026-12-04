-- =============================================================================
-- Migration 003: Dọn dữ liệu test mồ côi, xóa index trùng & đồng bộ ràng buộc ERD
-- Mục tiêu: Đưa PostgreSQL hiện tại khớp 100% với 001_init_schema.sql và ERD
-- =============================================================================

-- 1. Xóa dữ liệu test "mồ côi" (user_id không tồn tại trong bảng users)
DELETE FROM transactions
WHERE user_id NOT IN (SELECT id FROM users);

DELETE FROM budget_caps
WHERE user_id NOT IN (SELECT id FROM users);

DELETE FROM savings_goals
WHERE user_id NOT IN (SELECT id FROM users);

DELETE FROM user_category_overrides
WHERE user_id NOT IN (SELECT id FROM users);

-- 2. Xóa các index trùng lặp dư thừa
DROP INDEX IF EXISTS txn_user_date_idx;
DROP INDEX IF EXISTS txn_user_cat_idx;
DROP INDEX IF EXISTS idx_users_username;

-- 3. Đồng bộ kiểu dữ liệu tiền tệ của savings_goals sang NUMERIC(14, 2) + CHECK
ALTER TABLE savings_goals
    ALTER COLUMN target_amount TYPE NUMERIC(14, 2)
    USING ROUND(target_amount::numeric, 2);

ALTER TABLE savings_goals
    ALTER COLUMN monthly_required TYPE NUMERIC(14, 2)
    USING ROUND(monthly_required::numeric, 2);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_savings_goals_target_amount'
    ) THEN
        ALTER TABLE savings_goals
            ADD CONSTRAINT chk_savings_goals_target_amount CHECK (target_amount > 0);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_savings_goals_target_months'
    ) THEN
        ALTER TABLE savings_goals
            ADD CONSTRAINT chk_savings_goals_target_months CHECK (target_months >= 1);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_savings_goals_monthly_required'
    ) THEN
        ALTER TABLE savings_goals
            ADD CONSTRAINT chk_savings_goals_monthly_required CHECK (monthly_required >= 0);
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'chk_user_category_overrides_hit_count'
    ) THEN
        ALTER TABLE user_category_overrides
            ADD CONSTRAINT chk_user_category_overrides_hit_count CHECK (hit_count >= 1);
    END IF;
END $$;

-- 4. Bổ sung đầy đủ 4 khóa ngoại (FOREIGN KEY) trỏ về users(id)
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_transactions_user'
    ) THEN
        ALTER TABLE transactions
            ADD CONSTRAINT fk_transactions_user
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_budget_caps_user'
    ) THEN
        ALTER TABLE budget_caps
            ADD CONSTRAINT fk_budget_caps_user
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_savings_goals_user'
    ) THEN
        ALTER TABLE savings_goals
            ADD CONSTRAINT fk_savings_goals_user
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_user_category_overrides_user'
    ) THEN
        ALTER TABLE user_category_overrides
            ADD CONSTRAINT fk_user_category_overrides_user
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;
    END IF;
END $$;
