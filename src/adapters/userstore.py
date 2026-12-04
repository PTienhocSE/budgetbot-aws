"""Transaction store adapters.

Interface:
    add_transaction(user_id, txn) -> None       # txn = {date, description, amount, category, confidence}
    list_transactions(user_id, month=None) -> list[dict]
    summary(user_id, month=None) -> {category: {"total": float, "count": int}}
"""
import json
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _prepare_override_entry(
    description: str,
    corrected_category: str,
    original_category: str | None = None,
) -> tuple[str, str, str, str | None] | None:
    """Validate and normalize a description/category pair for personal override storage."""
    raw_desc = (description or "").strip()
    target_cat = (corrected_category or "").strip()
    if not raw_desc or not target_cat or target_cat.lower() in ("uncategorized", "none"):
        return None
    from src.nlp.preprocessor import normalize_override_key

    norm_key = normalize_override_key(raw_desc)
    if not norm_key:
        return None
    orig_cat = original_category.strip() if isinstance(original_category, str) and original_category.strip() else None
    return norm_key, raw_desc, target_cat, orig_cat


def _lookup_override_key(description: str) -> str:
    """Compute normalized override lookup key from a transaction description."""
    from src.nlp.preprocessor import normalize_override_key

    return normalize_override_key(description or "")


class PostgresUserStore:
    def __init__(self, url: str, minconn: int = 1, maxconn: int = 10):
        try:
            import psycopg2
            from psycopg2 import pool as pg_pool
        except ImportError:
            raise ImportError("psycopg2 not installed. Run: pip install psycopg2-binary")
        if not url:
            raise ValueError("USERSTORE_POSTGRES_URL must be set for Postgres backend")
        self.url = url
        self._psycopg2 = psycopg2
        self._pool = pg_pool.ThreadedConnectionPool(minconn=minconn, maxconn=maxconn, dsn=url)
        self._init_schema()

    def connection(self):
        """Thread-safe context manager borrowing a healthy autocommit connection from the pool."""
        from contextlib import contextmanager

        @contextmanager
        def _borrow():
            conn = self._pool.getconn()
            broken = False
            try:
                if conn.closed != 0:
                    broken = True
                    self._pool.putconn(conn, close=True)
                    conn = self._pool.getconn()
                    broken = False
                conn.autocommit = True
                yield conn
            except (self._psycopg2.OperationalError, self._psycopg2.InterfaceError):
                broken = True
                raise
            finally:
                try:
                    self._pool.putconn(conn, close=broken or conn.closed != 0)
                except Exception:
                    pass

        return _borrow()

    def close(self) -> None:
        if getattr(self, "_pool", None) is not None:
            self._pool.closeall()

    def _init_schema(self):
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS users (
                        id VARCHAR(64) PRIMARY KEY,
                        username VARCHAR(100) UNIQUE NOT NULL,
                        full_name VARCHAR(255) NOT NULL,
                        password_hash VARCHAR(255) NOT NULL,
                        email VARCHAR(255) UNIQUE,
                        is_active BOOLEAN NOT NULL DEFAULT TRUE,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    );

                    CREATE TABLE IF NOT EXISTS transactions (
                        id BIGSERIAL PRIMARY KEY,
                        user_id VARCHAR(64) NOT NULL,
                        txn_date DATE NOT NULL,
                        description TEXT NOT NULL,
                        amount NUMERIC(14,2) NOT NULL,
                        category VARCHAR(50) NOT NULL DEFAULT 'Other',
                        confidence VARCHAR(20) DEFAULT 'high',
                        engine VARCHAR(50) DEFAULT 'nlp_linear_svc',
                        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
                    );
                    CREATE INDEX IF NOT EXISTS idx_transactions_user_date ON transactions(user_id, txn_date);
                    CREATE INDEX IF NOT EXISTS idx_transactions_user_category ON transactions(user_id, category);

                    CREATE TABLE IF NOT EXISTS budget_caps (
                        id BIGSERIAL PRIMARY KEY,
                        user_id VARCHAR(64) NOT NULL,
                        category VARCHAR(50) NOT NULL,
                        amount NUMERIC(14,2) NOT NULL CHECK (amount >= 0),
                        month VARCHAR(7),
                        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        CONSTRAINT uq_budget_caps_user_category UNIQUE (user_id, category)
                    );
                    CREATE INDEX IF NOT EXISTS idx_budget_caps_user ON budget_caps(user_id);

                    CREATE TABLE IF NOT EXISTS user_category_overrides (
                        id BIGSERIAL PRIMARY KEY,
                        user_id VARCHAR(64) NOT NULL,
                        normalized_desc TEXT NOT NULL,
                        raw_description TEXT NOT NULL,
                        original_category VARCHAR(50),
                        corrected_category VARCHAR(50) NOT NULL,
                        hit_count INTEGER NOT NULL DEFAULT 1,
                        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                        CONSTRAINT uq_user_category_overrides UNIQUE (user_id, normalized_desc)
                    );
                    CREATE INDEX IF NOT EXISTS idx_user_category_overrides_user ON user_category_overrides(user_id);
                """)

    def add_transaction(self, user_id: str, txn: dict) -> dict:
        date_val = txn.get("date") or txn.get("txn_date")
        if not date_val:
            date_val = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        description = txn.get("description", "")
        amount = float(txn.get("amount", 0.0))
        category = txn.get("category") or "Other"
        confidence = txn.get("confidence") or "high"
        engine = txn.get("engine") or "nlp_linear_svc"

        sql = """
            INSERT INTO transactions (user_id, txn_date, description, amount, category, confidence, engine)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
            RETURNING id, txn_date, description, amount, category, confidence, engine, created_at, updated_at
        """
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (user_id, date_val, description, amount, category, confidence, engine))
                r = cur.fetchone()
                item = {
                    "id": r[0],
                    "date": str(r[1]),
                    "description": r[2],
                    "amount": float(r[3]),
                    "category": r[4],
                    "confidence": r[5],
                    "engine": r[6],
                    "created_at": r[7].isoformat() if hasattr(r[7], "isoformat") else str(r[7]),
                    "updated_at": r[8].isoformat() if hasattr(r[8], "isoformat") else str(r[8]),
                }
                txn["id"] = item["id"]
                return item

    def get_transaction(self, user_id: str, transaction_id: str | int) -> dict | None:
        try:
            tid = int(transaction_id)
        except (ValueError, TypeError):
            return None
        sql = """
            SELECT id, txn_date, description, amount, category, confidence, engine, created_at, updated_at
            FROM transactions
            WHERE user_id = %s AND id = %s
        """
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (user_id, tid))
                r = cur.fetchone()
                if not r:
                    return None
                return {
                    "id": r[0],
                    "date": str(r[1]),
                    "description": r[2],
                    "amount": float(r[3]),
                    "category": r[4],
                    "confidence": r[5],
                    "engine": r[6],
                    "created_at": r[7].isoformat() if hasattr(r[7], "isoformat") else str(r[7]),
                    "updated_at": r[8].isoformat() if hasattr(r[8], "isoformat") else str(r[8]),
                }

    def count_transactions(
        self,
        user_id: str,
        month: str | None = None,
        category: str | None = None,
        search: str | None = None,
    ) -> int:
        sql = "SELECT COUNT(*) FROM transactions WHERE user_id = %s"
        params: list = [user_id]
        if month:
            if len(month) == 10:
                sql += " AND txn_date = %s"
            elif len(month) == 4:
                sql += " AND to_char(txn_date, 'YYYY') = %s"
            else:
                sql += " AND to_char(txn_date, 'YYYY-MM') = %s"
            params.append(month)
        if category:
            sql += " AND LOWER(category) = LOWER(%s)"
            params.append(category)
        if search:
            sql += " AND (LOWER(description) LIKE LOWER(%s) OR LOWER(category) LIKE LOWER(%s))"
            like_val = f"%{search.strip()}%"
            params.extend([like_val, like_val])
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                r = cur.fetchone()
                return int(r[0]) if r else 0

    def list_transactions(
        self,
        user_id: str,
        month: str | None = None,
        category: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
        search: str | None = None,
    ) -> list[dict]:
        sql = """
            SELECT id, txn_date, description, amount, category, confidence, engine, created_at, updated_at
            FROM transactions
            WHERE user_id = %s
        """
        params: list = [user_id]
        if month:
            if len(month) == 10:
                sql += " AND txn_date = %s"
            elif len(month) == 4:
                sql += " AND to_char(txn_date, 'YYYY') = %s"
            else:
                sql += " AND to_char(txn_date, 'YYYY-MM') = %s"
            params.append(month)
        if category:
            sql += " AND LOWER(category) = LOWER(%s)"
            params.append(category)
        if search:
            sql += " AND (LOWER(description) LIKE LOWER(%s) OR LOWER(category) LIKE LOWER(%s))"
            like_val = f"%{search.strip()}%"
            params.extend([like_val, like_val])
        sql += " ORDER BY txn_date DESC, id DESC"
        if limit is not None:
            sql += " LIMIT %s"
            params.append(limit)
        if offset is not None:
            sql += " OFFSET %s"
            params.append(offset)

        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return [
                    {
                        "id": r[0],
                        "date": str(r[1]),
                        "description": r[2],
                        "amount": float(r[3]),
                        "category": r[4],
                        "confidence": r[5],
                        "engine": r[6],
                        "created_at": r[7].isoformat() if hasattr(r[7], "isoformat") else str(r[7]),
                        "updated_at": r[8].isoformat() if hasattr(r[8], "isoformat") else str(r[8]),
                    }
                    for r in cur.fetchall()
                ]

    def summary(self, user_id: str, month: str | None = None) -> dict:
        sql = "SELECT category, SUM(amount), COUNT(*) FROM transactions WHERE user_id = %s"
        params: list = [user_id]
        if month:
            if len(month) == 10:
                sql += " AND txn_date = %s"
            elif len(month) == 4:
                sql += " AND to_char(txn_date, 'YYYY') = %s"
            else:
                sql += " AND to_char(txn_date, 'YYYY-MM') = %s"
            params.append(month)
        sql += " GROUP BY category"
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                return {r[0]: {"total": float(r[1]), "count": int(r[2])} for r in cur.fetchall()}

    def update_transaction(self, user_id: str, transaction_id: str | int, updates: dict) -> dict:
        if not updates:
            return {}
        try:
            tid = int(transaction_id)
        except (ValueError, TypeError):
            return {}

        field_map = {
            "date": "txn_date",
            "txn_date": "txn_date",
            "description": "description",
            "amount": "amount",
            "category": "category",
            "confidence": "confidence",
            "engine": "engine",
        }

        expr_parts = []
        params = []
        for key, val in updates.items():
            if key in field_map:
                col = field_map[key]
                expr_parts.append(f"{col} = %s")
                if key in ("amount",) and val is not None:
                    params.append(float(val))
                else:
                    params.append(val)

        if not expr_parts:
            return {}

        params.extend([user_id, tid])
        sql = f"""
            UPDATE transactions
            SET {', '.join(expr_parts)}, updated_at = NOW()
            WHERE user_id = %s AND id = %s
            RETURNING id, txn_date, description, amount, category, confidence, engine, created_at, updated_at
        """
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, params)
                r = cur.fetchone()
                if r:
                    return {
                        "id": r[0],
                        "date": str(r[1]),
                        "description": r[2],
                        "amount": float(r[3]),
                        "category": r[4],
                        "confidence": r[5],
                        "engine": r[6],
                        "created_at": r[7].isoformat() if hasattr(r[7], "isoformat") else str(r[7]),
                        "updated_at": r[8].isoformat() if hasattr(r[8], "isoformat") else str(r[8]),
                    }
        return {}

    def delete_transaction(self, user_id: str, transaction_id: str | int) -> bool:
        try:
            tid = int(transaction_id)
        except (ValueError, TypeError):
            return False
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM transactions WHERE user_id = %s AND id = %s", (user_id, tid))
                return cur.rowcount > 0

    def save_category_override(
        self,
        user_id: str,
        description: str,
        corrected_category: str,
        original_category: str | None = None,
    ) -> dict | None:
        prepared = _prepare_override_entry(description, corrected_category, original_category)
        if not prepared:
            return None
        norm_key, raw_desc, target_cat, orig_cat = prepared
        sql = """
            INSERT INTO user_category_overrides
                (user_id, normalized_desc, raw_description, original_category, corrected_category, hit_count)
            VALUES (%s, %s, %s, %s, %s, 1)
            ON CONFLICT (user_id, normalized_desc)
            DO UPDATE SET
                raw_description = EXCLUDED.raw_description,
                original_category = COALESCE(EXCLUDED.original_category, user_category_overrides.original_category),
                corrected_category = EXCLUDED.corrected_category,
                hit_count = user_category_overrides.hit_count + 1,
                updated_at = NOW()
            RETURNING id, normalized_desc, raw_description, original_category, corrected_category, hit_count, updated_at
        """
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (user_id, norm_key, raw_desc, orig_cat, target_cat))
                r = cur.fetchone()
                if not r:
                    return None
                return {
                    "id": r[0],
                    "normalized_desc": r[1],
                    "raw_description": r[2],
                    "original_category": r[3],
                    "category": r[4],
                    "hit_count": int(r[5]),
                    "updated_at": r[6].isoformat() if hasattr(r[6], "isoformat") else str(r[6]),
                }

    def lookup_category_override(self, user_id: str, description: str) -> dict | None:
        norm_key = _lookup_override_key(description)
        if not norm_key:
            return None
        sql = """
            SELECT id, normalized_desc, raw_description, original_category, corrected_category, hit_count, updated_at
            FROM user_category_overrides
            WHERE user_id = %s AND normalized_desc = %s
        """
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (user_id, norm_key))
                r = cur.fetchone()
                if not r:
                    return None
                return {
                    "id": r[0],
                    "normalized_desc": r[1],
                    "raw_description": r[2],
                    "original_category": r[3],
                    "category": r[4],
                    "hit_count": int(r[5]),
                    "updated_at": r[6].isoformat() if hasattr(r[6], "isoformat") else str(r[6]),
                }

    def list_category_overrides(self, user_id: str) -> list[dict]:
        sql = """
            SELECT id, normalized_desc, raw_description, original_category, corrected_category, hit_count, updated_at
            FROM user_category_overrides
            WHERE user_id = %s
            ORDER BY updated_at DESC, id DESC
        """
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(sql, (user_id,))
                return [
                    {
                        "id": r[0],
                        "normalized_desc": r[1],
                        "raw_description": r[2],
                        "original_category": r[3],
                        "category": r[4],
                        "hit_count": int(r[5]),
                        "updated_at": r[6].isoformat() if hasattr(r[6], "isoformat") else str(r[6]),
                    }
                    for r in cur.fetchall()
                ]

    def delete_category_override(self, user_id: str, override_id: str | int) -> bool:
        try:
            oid = int(override_id)
        except (ValueError, TypeError):
            return False
        with self.connection() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM user_category_overrides WHERE user_id = %s AND id = %s", (user_id, oid))
                return cur.rowcount > 0


class SQLiteUserStore:
    def __init__(self, db_path: str):
        import sqlite3
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db_path, check_same_thread=False)
        self._init_schema()

    def _init_schema(self):
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                txn_date TEXT NOT NULL,
                description TEXT,
                amount REAL,
                category TEXT,
                confidence TEXT,
                engine TEXT DEFAULT 'nlp_linear_svc',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE INDEX IF NOT EXISTS txn_user_date_idx ON transactions(user_id, txn_date);
            CREATE INDEX IF NOT EXISTS txn_user_cat_idx ON transactions(user_id, category);

            CREATE TABLE IF NOT EXISTS user_category_overrides (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                normalized_desc TEXT NOT NULL,
                raw_description TEXT NOT NULL,
                original_category TEXT,
                corrected_category TEXT NOT NULL,
                hit_count INTEGER NOT NULL DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, normalized_desc)
            );
            CREATE INDEX IF NOT EXISTS idx_user_category_overrides_user ON user_category_overrides(user_id);
        """)
        txn_cols = {r[1] for r in self.conn.execute("PRAGMA table_info(transactions)").fetchall()}
        if "engine" not in txn_cols:
            self.conn.execute("ALTER TABLE transactions ADD COLUMN engine TEXT DEFAULT 'nlp_linear_svc'")
        if "updated_at" not in txn_cols:
            self.conn.execute("ALTER TABLE transactions ADD COLUMN updated_at TEXT")
        self.conn.commit()

    def add_transaction(self, user_id: str, txn: dict) -> dict:
        date_val = txn.get("date") or txn.get("txn_date")
        if not date_val:
            date_val = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        description = txn.get("description", "")
        amount = float(txn.get("amount", 0.0))
        category = txn.get("category") or "Other"
        confidence = txn.get("confidence") or "high"
        engine = txn.get("engine") or "nlp_linear_svc"

        cur = self.conn.execute(
            "INSERT INTO transactions (user_id, txn_date, description, amount, category, confidence, engine) "
            "VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, date_val, description, amount, category, confidence, engine),
        )
        self.conn.commit()
        inserted_id = cur.lastrowid
        txn["id"] = inserted_id
        return {
            "id": inserted_id,
            "date": date_val,
            "description": description,
            "amount": amount,
            "category": category,
            "confidence": confidence,
            "engine": engine,
        }

    def get_transaction(self, user_id: str, transaction_id: str | int) -> dict | None:
        try:
            tid = int(transaction_id)
        except (ValueError, TypeError):
            return None
        cur = self.conn.execute(
            "SELECT id, txn_date, description, amount, category, confidence, engine, created_at, updated_at "
            "FROM transactions WHERE user_id = ? AND id = ?",
            (user_id, tid),
        )
        r = cur.fetchone()
        if not r:
            return None
        return {
            "id": r[0],
            "date": str(r[1]),
            "description": r[2],
            "amount": float(r[3]),
            "category": r[4],
            "confidence": r[5],
            "engine": r[6],
            "created_at": str(r[7]),
            "updated_at": str(r[8]),
        }

    def count_transactions(
        self,
        user_id: str,
        month: str | None = None,
        category: str | None = None,
        search: str | None = None,
    ) -> int:
        sql = "SELECT COUNT(*) FROM transactions WHERE user_id = ?"
        params: list = [user_id]
        if month:
            if len(month) == 10:
                sql += " AND txn_date = ?"
            elif len(month) == 4:
                sql += " AND substr(txn_date, 1, 4) = ?"
            else:
                sql += " AND substr(txn_date, 1, 7) = ?"
            params.append(month)
        if category:
            sql += " AND LOWER(category) = LOWER(?)"
            params.append(category)
        if search:
            sql += " AND (LOWER(description) LIKE LOWER(?) OR LOWER(category) LIKE LOWER(?))"
            like_val = f"%{search.strip()}%"
            params.extend([like_val, like_val])
        cur = self.conn.execute(sql, params)
        r = cur.fetchone()
        return int(r[0]) if r else 0

    def list_transactions(
        self,
        user_id: str,
        month: str | None = None,
        category: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
        search: str | None = None,
    ) -> list[dict]:
        sql = (
            "SELECT id, txn_date, description, amount, category, confidence, engine, created_at, updated_at "
            "FROM transactions WHERE user_id = ?"
        )
        params: list = [user_id]
        if month:
            if len(month) == 10:
                sql += " AND txn_date = ?"
            elif len(month) == 4:
                sql += " AND substr(txn_date, 1, 4) = ?"
            else:
                sql += " AND substr(txn_date, 1, 7) = ?"
            params.append(month)
        if category:
            sql += " AND LOWER(category) = LOWER(?)"
            params.append(category)
        if search:
            sql += " AND (LOWER(description) LIKE LOWER(?) OR LOWER(category) LIKE LOWER(?))"
            like_val = f"%{search.strip()}%"
            params.extend([like_val, like_val])
        sql += " ORDER BY txn_date DESC, id DESC"
        if limit is not None:
            sql += " LIMIT ?"
            params.append(limit)
        if offset is not None:
            sql += " OFFSET ?"
            params.append(offset)
        cur = self.conn.execute(sql, params)
        return [
            {
                "id": r[0],
                "date": str(r[1]),
                "description": r[2],
                "amount": float(r[3]),
                "category": r[4],
                "confidence": r[5],
                "engine": r[6],
                "created_at": str(r[7]),
                "updated_at": str(r[8]),
            }
            for r in cur.fetchall()
        ]

    def summary(self, user_id: str, month: str | None = None) -> dict:
        return _aggregate(self.list_transactions(user_id, month))

    def update_transaction(self, user_id: str, transaction_id: str | int, updates: dict) -> dict:
        if not updates:
            return {}
        try:
            tid = int(transaction_id)
        except (ValueError, TypeError):
            return {}
        field_map = {
            "date": "txn_date",
            "txn_date": "txn_date",
            "description": "description",
            "amount": "amount",
            "category": "category",
            "confidence": "confidence",
            "engine": "engine",
        }
        expr_parts = []
        params = []
        for key, val in updates.items():
            if key in field_map:
                expr_parts.append(f"{field_map[key]} = ?")
                if key in ("amount",) and val is not None:
                    params.append(float(val))
                else:
                    params.append(val)
        if not expr_parts:
            return {}
        expr_parts.append("updated_at = CURRENT_TIMESTAMP")
        sql = f"UPDATE transactions SET {', '.join(expr_parts)} WHERE user_id = ? AND id = ?"
        params.extend([user_id, tid])
        cur = self.conn.execute(sql, params)
        self.conn.commit()
        if cur.rowcount == 0:
            return {}
        return self.get_transaction(user_id, tid) or {}

    def delete_transaction(self, user_id: str, transaction_id: str | int) -> bool:
        try:
            tid = int(transaction_id)
        except (ValueError, TypeError):
            return False
        cur = self.conn.execute("DELETE FROM transactions WHERE user_id = ? AND id = ?", (user_id, tid))
        self.conn.commit()
        return cur.rowcount > 0

    def save_category_override(
        self,
        user_id: str,
        description: str,
        corrected_category: str,
        original_category: str | None = None,
    ) -> dict | None:
        prepared = _prepare_override_entry(description, corrected_category, original_category)
        if not prepared:
            return None
        norm_key, raw_desc, target_cat, orig_cat = prepared
        self.conn.execute(
            """
            INSERT INTO user_category_overrides
                (user_id, normalized_desc, raw_description, original_category, corrected_category, hit_count)
            VALUES (?, ?, ?, ?, ?, 1)
            ON CONFLICT(user_id, normalized_desc)
            DO UPDATE SET
                raw_description = excluded.raw_description,
                original_category = COALESCE(excluded.original_category, user_category_overrides.original_category),
                corrected_category = excluded.corrected_category,
                hit_count = user_category_overrides.hit_count + 1,
                updated_at = CURRENT_TIMESTAMP
            """,
            (user_id, norm_key, raw_desc, orig_cat, target_cat),
        )
        self.conn.commit()
        return self.lookup_category_override(user_id, description)

    def lookup_category_override(self, user_id: str, description: str) -> dict | None:
        norm_key = _lookup_override_key(description)
        if not norm_key:
            return None
        cur = self.conn.execute(
            "SELECT id, normalized_desc, raw_description, original_category, corrected_category, hit_count, updated_at "
            "FROM user_category_overrides WHERE user_id = ? AND normalized_desc = ?",
            (user_id, norm_key),
        )
        r = cur.fetchone()
        if not r:
            return None
        return {
            "id": r[0],
            "normalized_desc": r[1],
            "raw_description": r[2],
            "original_category": r[3],
            "category": r[4],
            "hit_count": int(r[5]),
            "updated_at": str(r[6]),
        }

    def list_category_overrides(self, user_id: str) -> list[dict]:
        cur = self.conn.execute(
            "SELECT id, normalized_desc, raw_description, original_category, corrected_category, hit_count, updated_at "
            "FROM user_category_overrides WHERE user_id = ? ORDER BY updated_at DESC, id DESC",
            (user_id,),
        )
        return [
            {
                "id": r[0],
                "normalized_desc": r[1],
                "raw_description": r[2],
                "original_category": r[3],
                "category": r[4],
                "hit_count": int(r[5]),
                "updated_at": str(r[6]),
            }
            for r in cur.fetchall()
        ]

    def delete_category_override(self, user_id: str, override_id: str | int) -> bool:
        try:
            oid = int(override_id)
        except (ValueError, TypeError):
            return False
        cur = self.conn.execute(
            "DELETE FROM user_category_overrides WHERE user_id = ? AND id = ?",
            (user_id, oid),
        )
        self.conn.commit()
        return cur.rowcount > 0


def _aggregate(rows: list) -> dict:
    agg: dict = defaultdict(lambda: {"total": 0.0, "count": 0})
    for r in rows:
        cat = r.get("category", "Other")
        agg[cat]["total"] += float(r.get("amount", 0))
        agg[cat]["count"] += 1
    return {k: v for k, v in agg.items()}
