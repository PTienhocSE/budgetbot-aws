"""
Transactional Database Adapter for Personal Finance RAG.
Provides deterministic SQL queries and transaction storage.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from contextlib import contextmanager
from datetime import datetime
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any, Dict, Iterator, List, Optional

from pfm_rag.schema import Transaction


class DatabaseAdapter(ABC):
    @abstractmethod
    def save_transactions(self, transactions: List[Transaction]) -> None:
        pass

    @abstractmethod
    def get_transactions(
        self,
        user_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        category: Optional[str] = None,
        categories: Optional[List[str]] = None,
    ) -> List[Transaction]:
        pass

    def get_transaction(self, user_id: str, transaction_id: str) -> Optional[Transaction]:
        for tx in self.get_transactions(user_id):
            if tx.id == transaction_id:
                return tx
        return None

    @abstractmethod
    def compute_period_metrics(
        self,
        user_id: str,
        start_date: datetime,
        end_date: datetime,
        category: Optional[str] = None,
        categories: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        pass

    @abstractmethod
    def delete_transaction(self, user_id: str, transaction_id: str) -> bool:
        pass


class SQLiteDatabaseAdapter(DatabaseAdapter):
    """
    Thread-safe SQLite transactional store with multi-tenant primary key isolation.
    """

    def __init__(self, db_path: str = ":memory:"):
        self.db_path = db_path
        self._lock = threading.RLock()
        if db_path == ":memory:":
            self._persistent_conn: Optional[sqlite3.Connection] = sqlite3.connect(
                ":memory:", check_same_thread=False
            )
            self._persistent_conn.row_factory = sqlite3.Row
        else:
            parent = Path(db_path).expanduser().resolve().parent
            parent.mkdir(parents=True, exist_ok=True)
            self._persistent_conn = None
        self._init_db()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            if self._persistent_conn is not None:
                try:
                    yield self._persistent_conn
                    self._persistent_conn.commit()
                except Exception:
                    self._persistent_conn.rollback()
                    raise
            else:
                conn = sqlite3.connect(self.db_path, timeout=30.0, check_same_thread=False)
                conn.row_factory = sqlite3.Row
                try:
                    yield conn
                    conn.commit()
                except Exception:
                    conn.rollback()
                    raise
                finally:
                    conn.close()

    def _init_db(self) -> None:
        with self._connection() as conn:
            if self.db_path != ":memory:":
                conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS transactions (
                    id TEXT NOT NULL,
                    user_id TEXT NOT NULL,
                    date TEXT NOT NULL,
                    amount REAL NOT NULL,
                    category TEXT NOT NULL,
                    description TEXT,
                    wallet_type TEXT,
                    is_income INTEGER NOT NULL,
                    metadata TEXT NOT NULL DEFAULT '{}',
                    PRIMARY KEY (user_id, id)
                )
                """
            )
            # Migrate older databases (single-column PK on id, or missing metadata column)
            table_info = conn.execute("PRAGMA table_info(transactions)").fetchall()
            cols = {row["name"] for row in table_info}
            pk_cols = [row["name"] for row in table_info if row["pk"] > 0]
            if pk_cols == ["id"]:
                has_meta = "metadata" in cols
                meta_select = "COALESCE(metadata, '{}')" if has_meta else "'{}'"
                conn.execute(
                    """
                    CREATE TABLE transactions_v2 (
                        id TEXT NOT NULL,
                        user_id TEXT NOT NULL,
                        date TEXT NOT NULL,
                        amount REAL NOT NULL,
                        category TEXT NOT NULL,
                        description TEXT,
                        wallet_type TEXT,
                        is_income INTEGER NOT NULL,
                        metadata TEXT NOT NULL DEFAULT '{}',
                        PRIMARY KEY (user_id, id)
                    )
                    """
                )
                conn.execute(
                    f"""
                    INSERT OR REPLACE INTO transactions_v2 (
                        id, user_id, date, amount, category, description, wallet_type, is_income, metadata
                    )
                    SELECT id, user_id, date, amount, category, description, wallet_type, is_income, {meta_select}
                    FROM transactions
                    """
                )
                conn.execute("DROP TABLE transactions")
                conn.execute("ALTER TABLE transactions_v2 RENAME TO transactions")
            elif "metadata" not in cols:
                conn.execute("ALTER TABLE transactions ADD COLUMN metadata TEXT NOT NULL DEFAULT '{}'")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tx_user_date ON transactions(user_id, date)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_tx_user_cat ON transactions(user_id, category)")

    @staticmethod
    def _row_to_transaction(row: sqlite3.Row) -> Transaction:
        raw_meta = row["metadata"] if "metadata" in row.keys() and row["metadata"] else "{}"
        try:
            metadata = json.loads(raw_meta)
            if not isinstance(metadata, dict):
                metadata = {}
        except (ValueError, TypeError):
            metadata = {}

        return Transaction(
            id=row["id"],
            user_id=row["user_id"],
            date=datetime.fromisoformat(row["date"]),
            amount=row["amount"],
            category=row["category"],
            description=row["description"] or "",
            wallet_type=row["wallet_type"] or "Tiền mặt",
            is_income=bool(row["is_income"]),
            metadata=metadata,
        )

    @staticmethod
    def _resolve_categories(
        category: Optional[str],
        categories: Optional[List[str]],
    ) -> List[str]:
        resolved: List[str] = []
        if categories:
            for c in categories:
                if c and c not in resolved:
                    resolved.append(c)
        if category and category not in resolved:
            resolved.append(category)
        return resolved

    def save_transactions(self, transactions: List[Transaction]) -> None:
        if not transactions:
            return
        with self._connection() as conn:
            conn.executemany(
                """
                INSERT INTO transactions (
                    id, user_id, date, amount, category, description, wallet_type, is_income, metadata
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(user_id, id) DO UPDATE SET
                    date = excluded.date,
                    amount = excluded.amount,
                    category = excluded.category,
                    description = excluded.description,
                    wallet_type = excluded.wallet_type,
                    is_income = excluded.is_income,
                    metadata = excluded.metadata
                """,
                [
                    (
                        t.id,
                        t.user_id,
                        t.date.isoformat(),
                        t.amount,
                        t.category,
                        t.description,
                        t.wallet_type,
                        1 if t.is_income else 0,
                        json.dumps(t.metadata, ensure_ascii=False),
                    )
                    for t in transactions
                ],
            )

    def get_transaction(self, user_id: str, transaction_id: str) -> Optional[Transaction]:
        with self._connection() as conn:
            row = conn.execute(
                "SELECT * FROM transactions WHERE user_id = ? AND id = ?",
                (user_id, transaction_id),
            ).fetchone()
            return self._row_to_transaction(row) if row else None

    def get_transactions(
        self,
        user_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        category: Optional[str] = None,
        categories: Optional[List[str]] = None,
    ) -> List[Transaction]:
        query = "SELECT * FROM transactions WHERE user_id = ?"
        params: List[Any] = [user_id]

        if start_date:
            query += " AND date >= ?"
            params.append(start_date.isoformat())
        if end_date:
            query += " AND date <= ?"
            params.append(end_date.isoformat())

        target_cats = self._resolve_categories(category, categories)
        if len(target_cats) == 1:
            query += " AND category = ?"
            params.append(target_cats[0])
        elif len(target_cats) > 1:
            placeholders = ", ".join("?" for _ in target_cats)
            query += f" AND category IN ({placeholders})"
            params.extend(target_cats)

        query += " ORDER BY date DESC"

        with self._connection() as conn:
            rows = conn.execute(query, params).fetchall()
            return [self._row_to_transaction(row) for row in rows]

    def compute_period_metrics(
        self,
        user_id: str,
        start_date: datetime,
        end_date: datetime,
        category: Optional[str] = None,
        categories: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Executes verified deterministic SQL aggregations for totals, averages, and breakdowns.
        """
        params: List[Any] = [user_id, start_date.isoformat(), end_date.isoformat()]
        target_cats = self._resolve_categories(category, categories)

        cat_filter = ""
        if len(target_cats) == 1:
            cat_filter = " AND category = ?"
            params.append(target_cats[0])
        elif len(target_cats) > 1:
            placeholders = ", ".join("?" for _ in target_cats)
            cat_filter = f" AND category IN ({placeholders})"
            params.extend(target_cats)

        with self._connection() as conn:
            exp_row = conn.execute(
                f"""
                SELECT
                    COUNT(*) as count,
                    COALESCE(SUM(amount), 0.0) as total,
                    COALESCE(AVG(amount), 0.0) as avg_amount,
                    COALESCE(MAX(amount), 0.0) as max_amount,
                    COALESCE(MIN(amount), 0.0) as min_amount
                FROM transactions
                WHERE user_id = ? AND date >= ? AND date <= ? AND is_income = 0 {cat_filter}
                """,
                params,
            ).fetchone()

            inc_params = [user_id, start_date.isoformat(), end_date.isoformat()]
            inc_row = conn.execute(
                """
                SELECT COALESCE(SUM(amount), 0.0) as total_income
                FROM transactions
                WHERE user_id = ? AND date >= ? AND date <= ? AND is_income = 1
                """,
                inc_params,
            ).fetchone()

            breakdown_params = [user_id, start_date.isoformat(), end_date.isoformat()]
            breakdown_filter = ""
            if len(target_cats) > 1:
                placeholders = ", ".join("?" for _ in target_cats)
                breakdown_filter = f" AND category IN ({placeholders})"
                breakdown_params.extend(target_cats)

            cat_rows = conn.execute(
                f"""
                SELECT category, SUM(amount) as cat_total, COUNT(*) as cat_count
                FROM transactions
                WHERE user_id = ? AND date >= ? AND date <= ? AND is_income = 0 {breakdown_filter}
                GROUP BY category
                ORDER BY cat_total DESC
                """,
                breakdown_params,
            ).fetchall()

            total_exp = float(exp_row["total"])
            total_inc = float(inc_row["total_income"])
            net_savings = total_inc - total_exp
            savings_rate = (net_savings / total_inc * 100) if total_inc > 0 else 0.0

            return {
                "transaction_count": int(exp_row["count"]),
                "total_expense": total_exp,
                "average_expense": float(exp_row["avg_amount"]),
                "max_expense": float(exp_row["max_amount"]),
                "min_expense": float(exp_row["min_amount"]),
                "total_income": total_inc,
                "net_savings": net_savings,
                "savings_rate_pct": round(savings_rate, 2),
                "category_breakdown": {row["category"]: float(row["cat_total"]) for row in cat_rows},
            }

    def delete_transaction(self, user_id: str, transaction_id: str) -> bool:
        with self._connection() as conn:
            cursor = conn.execute(
                "DELETE FROM transactions WHERE user_id = ? AND id = ?",
                (user_id, transaction_id),
            )
            return cursor.rowcount > 0

    def close(self) -> None:
        with self._lock:
            if self._persistent_conn is not None:
                self._persistent_conn.close()
                self._persistent_conn = None


class PostgreSQLDatabaseAdapter(DatabaseAdapter):
    """
    Production PostgreSQL transactional store implementing ADR 0006.
    Supports psycopg (v3) or psycopg2 via lazy driver import.
    """

    def __init__(self, dsn: str, auto_init: bool = True):
        if not dsn:
            raise ValueError("A PostgreSQL DSN connection string is required.")
        self.dsn = dsn
        self._driver_name, self._driver = self._load_driver()
        if auto_init:
            self._init_db()

    @staticmethod
    def _load_driver() -> tuple[str, Any]:
        try:
            import psycopg
            from psycopg.rows import dict_row

            return "psycopg", (psycopg, dict_row)
        except ImportError:
            pass
        try:
            import psycopg2
            from psycopg2.extras import RealDictCursor

            return "psycopg2", (psycopg2, RealDictCursor)
        except ImportError as exc:
            raise ImportError(
                "PostgreSQLDatabaseAdapter requires 'psycopg[binary]' or 'psycopg2-binary'. "
                "Install with: pip install 'pfm-rag[postgres]'"
            ) from exc

    @contextmanager
    def _connection(self) -> Iterator[Any]:
        if self._driver_name == "psycopg":
            psycopg, dict_row = self._driver
            conn = psycopg.connect(self.dsn, row_factory=dict_row)
        else:
            psycopg2, _ = self._driver
            conn = psycopg2.connect(self.dsn)
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _cursor(self, conn: Any) -> Any:
        if self._driver_name == "psycopg2":
            _, RealDictCursor = self._driver
            return conn.cursor(cursor_factory=RealDictCursor)
        return conn.cursor()

    def _init_db(self) -> None:
        with self._connection() as conn:
            with self._cursor(conn) as cur:
                cur.execute(
                    """
                    CREATE TABLE IF NOT EXISTS transactions (
                        id TEXT NOT NULL,
                        user_id TEXT NOT NULL,
                        date TIMESTAMP NOT NULL,
                        amount DOUBLE PRECISION NOT NULL,
                        category TEXT NOT NULL,
                        description TEXT DEFAULT '',
                        wallet_type TEXT DEFAULT 'Tiền mặt',
                        is_income BOOLEAN NOT NULL DEFAULT FALSE,
                        metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
                        PRIMARY KEY (user_id, id)
                    )
                    """
                )
                cur.execute(
                    "CREATE INDEX IF NOT EXISTS idx_pg_tx_user_date ON transactions(user_id, date)"
                )
                cur.execute(
                    "CREATE INDEX IF NOT EXISTS idx_pg_tx_user_cat ON transactions(user_id, category)"
                )

    @staticmethod
    def _row_to_transaction(row: Dict[str, Any]) -> Transaction:
        raw_meta = row.get("metadata")
        if isinstance(raw_meta, str):
            try:
                metadata = json.loads(raw_meta)
            except (ValueError, TypeError):
                metadata = {}
        elif isinstance(raw_meta, dict):
            metadata = raw_meta
        else:
            metadata = {}

        dt_val = row["date"]
        if isinstance(dt_val, str):
            dt_val = datetime.fromisoformat(dt_val)

        return Transaction(
            id=row["id"],
            user_id=row["user_id"],
            date=dt_val,
            amount=float(row["amount"]),
            category=row["category"],
            description=row.get("description") or "",
            wallet_type=row.get("wallet_type") or "Tiền mặt",
            is_income=bool(row["is_income"]),
            metadata=metadata,
        )

    def save_transactions(self, transactions: List[Transaction]) -> None:
        if not transactions:
            return
        with self._connection() as conn:
            with self._cursor(conn) as cur:
                cur.executemany(
                    """
                    INSERT INTO transactions (
                        id, user_id, date, amount, category, description, wallet_type, is_income, metadata
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
                    ON CONFLICT (user_id, id) DO UPDATE SET
                        date = EXCLUDED.date,
                        amount = EXCLUDED.amount,
                        category = EXCLUDED.category,
                        description = EXCLUDED.description,
                        wallet_type = EXCLUDED.wallet_type,
                        is_income = EXCLUDED.is_income,
                        metadata = EXCLUDED.metadata
                    """,
                    [
                        (
                            t.id,
                            t.user_id,
                            t.date,
                            t.amount,
                            t.category,
                            t.description,
                            t.wallet_type,
                            bool(t.is_income),
                            json.dumps(t.metadata, ensure_ascii=False),
                        )
                        for t in transactions
                    ],
                )

    def get_transaction(self, user_id: str, transaction_id: str) -> Optional[Transaction]:
        with self._connection() as conn:
            with self._cursor(conn) as cur:
                cur.execute(
                    "SELECT * FROM transactions WHERE user_id = %s AND id = %s",
                    (user_id, transaction_id),
                )
                row = cur.fetchone()
                return self._row_to_transaction(dict(row)) if row else None

    def get_transactions(
        self,
        user_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        category: Optional[str] = None,
        categories: Optional[List[str]] = None,
    ) -> List[Transaction]:
        query = "SELECT * FROM transactions WHERE user_id = %s"
        params: List[Any] = [user_id]

        if start_date:
            query += " AND date >= %s"
            params.append(start_date)
        if end_date:
            query += " AND date <= %s"
            params.append(end_date)

        target_cats = SQLiteDatabaseAdapter._resolve_categories(category, categories)
        if len(target_cats) == 1:
            query += " AND category = %s"
            params.append(target_cats[0])
        elif len(target_cats) > 1:
            placeholders = ", ".join("%s" for _ in target_cats)
            query += f" AND category IN ({placeholders})"
            params.extend(target_cats)

        query += " ORDER BY date DESC"

        with self._connection() as conn:
            with self._cursor(conn) as cur:
                cur.execute(query, params)
                rows = cur.fetchall()
                return [self._row_to_transaction(dict(r)) for r in rows]

    def compute_period_metrics(
        self,
        user_id: str,
        start_date: datetime,
        end_date: datetime,
        category: Optional[str] = None,
        categories: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        params: List[Any] = [user_id, start_date, end_date]
        target_cats = SQLiteDatabaseAdapter._resolve_categories(category, categories)

        cat_filter = ""
        if len(target_cats) == 1:
            cat_filter = " AND category = %s"
            params.append(target_cats[0])
        elif len(target_cats) > 1:
            placeholders = ", ".join("%s" for _ in target_cats)
            cat_filter = f" AND category IN ({placeholders})"
            params.extend(target_cats)

        with self._connection() as conn:
            with self._cursor(conn) as cur:
                cur.execute(
                    f"""
                    SELECT
                        COUNT(*) AS count,
                        COALESCE(SUM(amount), 0.0) AS total,
                        COALESCE(AVG(amount), 0.0) AS avg_amount,
                        COALESCE(MAX(amount), 0.0) AS max_amount,
                        COALESCE(MIN(amount), 0.0) AS min_amount
                    FROM transactions
                    WHERE user_id = %s AND date >= %s AND date <= %s AND is_income = FALSE {cat_filter}
                    """,
                    params,
                )
                exp_row = cur.fetchone()

                cur.execute(
                    """
                    SELECT COALESCE(SUM(amount), 0.0) AS total_income
                    FROM transactions
                    WHERE user_id = %s AND date >= %s AND date <= %s AND is_income = TRUE
                    """,
                    (user_id, start_date, end_date),
                )
                inc_row = cur.fetchone()

                breakdown_params: List[Any] = [user_id, start_date, end_date]
                breakdown_filter = ""
                if len(target_cats) > 1:
                    placeholders = ", ".join("%s" for _ in target_cats)
                    breakdown_filter = f" AND category IN ({placeholders})"
                    breakdown_params.extend(target_cats)

                cur.execute(
                    f"""
                    SELECT category, SUM(amount) AS cat_total, COUNT(*) AS cat_count
                    FROM transactions
                    WHERE user_id = %s AND date >= %s AND date <= %s AND is_income = FALSE {breakdown_filter}
                    GROUP BY category
                    ORDER BY cat_total DESC
                    """,
                    breakdown_params,
                )
                cat_rows = cur.fetchall()

        total_exp = float(exp_row["total"])
        total_inc = float(inc_row["total_income"])
        net_savings = total_inc - total_exp
        savings_rate = (net_savings / total_inc * 100) if total_inc > 0 else 0.0

        return {
            "transaction_count": int(exp_row["count"]),
            "total_expense": total_exp,
            "average_expense": float(exp_row["avg_amount"]),
            "max_expense": float(exp_row["max_amount"]),
            "min_expense": float(exp_row["min_amount"]),
            "total_income": total_inc,
            "net_savings": net_savings,
            "savings_rate_pct": round(savings_rate, 2),
            "category_breakdown": {r["category"]: float(r["cat_total"]) for r in cat_rows},
        }

    def delete_transaction(self, user_id: str, transaction_id: str) -> bool:
        with self._connection() as conn:
            with self._cursor(conn) as cur:
                cur.execute(
                    "DELETE FROM transactions WHERE user_id = %s AND id = %s",
                    (user_id, transaction_id),
                )
                return cur.rowcount > 0

