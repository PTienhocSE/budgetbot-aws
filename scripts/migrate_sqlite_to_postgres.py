"""Idempotent migration tool: copy users, transactions, and budget_caps from SQLite to PostgreSQL."""

from __future__ import annotations

import argparse
from collections import Counter
import os
from pathlib import Path
import sqlite3
import sys
from typing import Any, Dict, List, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

try:
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")
except ImportError:
    pass


def _table_exists_sqlite(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()
    return row is not None


def _read_sqlite_snapshot(sqlite_path: str) -> Dict[str, List[Dict[str, Any]]]:
    if not Path(sqlite_path).exists():
        raise FileNotFoundError(f"SQLite file not found: {sqlite_path}")

    conn = sqlite3.connect(sqlite_path)
    conn.row_factory = sqlite3.Row
    try:
        snapshot: Dict[str, List[Dict[str, Any]]] = {
            "users": [],
            "transactions": [],
            "budget_caps": [],
        }
        if _table_exists_sqlite(conn, "users"):
            snapshot["users"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, username, full_name, password_hash FROM users ORDER BY id"
                ).fetchall()
            ]
        if _table_exists_sqlite(conn, "transactions"):
            snapshot["transactions"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT id, user_id, txn_date, description, amount, category, confidence, engine "
                    "FROM transactions ORDER BY id"
                ).fetchall()
            ]
        if _table_exists_sqlite(conn, "budget_caps"):
            snapshot["budget_caps"] = [
                dict(r)
                for r in conn.execute(
                    "SELECT user_id, category, amount FROM budget_caps ORDER BY user_id, category"
                ).fetchall()
            ]
        return snapshot
    finally:
        conn.close()


def _txn_signature(user_id: str, txn_date: str, description: str, amount: float, category: str) -> Tuple[str, str, str, str, str]:
    return (
        str(user_id),
        str(txn_date)[:10],
        str(description or "").strip(),
        f"{float(amount):.2f}",
        str(category or "Other").strip(),
    )


def migrate_sqlite_to_postgres(
    sqlite_path: str,
    postgres_url: str,
    pg_conn: Any = None,
) -> Dict[str, int]:
    """
    Copies users, transactions, and budget_caps from SQLite into PostgreSQL idempotently.
    Safe to re-run without duplicating records.
    """
    snapshot = _read_sqlite_snapshot(sqlite_path)

    owns_conn = pg_conn is None
    if owns_conn:
        try:
            import psycopg2
        except ImportError as exc:
            raise ImportError("psycopg2-binary is required. Install with: pip install psycopg2-binary") from exc
        pg_conn = psycopg2.connect(postgres_url)

    stats = {
        "users_inserted": 0,
        "users_skipped": 0,
        "transactions_inserted": 0,
        "transactions_skipped": 0,
        "caps_upserted": 0,
    }

    try:
        with pg_conn.cursor() as cur:
            # Ensure target schema exists even if scripts/migrate.py was not run first
            cur.execute(
                """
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
                """
            )

            # 1. Migrate users (skip on existing id OR username)
            for u in snapshot["users"]:
                cur.execute(
                    "SELECT 1 FROM users WHERE id = %s OR username = %s;",
                    (u["id"], u["username"]),
                )
                if cur.fetchone():
                    stats["users_skipped"] += 1
                    continue
                cur.execute(
                    """
                    INSERT INTO users (id, username, full_name, password_hash)
                    VALUES (%s, %s, %s, %s);
                    """,
                    (u["id"], u["username"], u["full_name"], u["password_hash"]),
                )
                stats["users_inserted"] += 1

            # 2. Migrate transactions (multiset signature match prevents duplicates across reruns)
            cur.execute(
                "SELECT user_id, txn_date, description, amount, category FROM transactions;"
            )
            existing_counts = Counter(
                _txn_signature(r[0], str(r[1]), r[2], float(r[3]), r[4])
                for r in cur.fetchall()
            )
            seen_in_sqlite: Counter = Counter()

            for t in snapshot["transactions"]:
                date_str = str(t["txn_date"])[:10]
                sig = _txn_signature(
                    t["user_id"],
                    date_str,
                    t.get("description") or "",
                    float(t["amount"]),
                    t.get("category") or "Other",
                )
                seen_in_sqlite[sig] += 1
                if seen_in_sqlite[sig] <= existing_counts[sig]:
                    stats["transactions_skipped"] += 1
                    continue

                cur.execute(
                    """
                    INSERT INTO transactions (
                        user_id, txn_date, description, amount, category, confidence, engine
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s);
                    """,
                    (
                        t["user_id"],
                        date_str,
                        t.get("description") or "",
                        float(t["amount"]),
                        t.get("category") or "Other",
                        t.get("confidence") or "high",
                        t.get("engine") or "nlp_linear_svc",
                    ),
                )
                stats["transactions_inserted"] += 1

            # 3. Migrate budget_caps
            for c in snapshot["budget_caps"]:
                cur.execute(
                    """
                    INSERT INTO budget_caps (user_id, category, amount, updated_at)
                    VALUES (%s, %s, %s, NOW())
                    ON CONFLICT (user_id, category)
                    DO UPDATE SET amount = EXCLUDED.amount, updated_at = NOW();
                    """,
                    (c["user_id"], c["category"], float(c["amount"])),
                )
                stats["caps_upserted"] += 1

        if owns_conn:
            pg_conn.commit()
    except Exception:
        if owns_conn:
            pg_conn.rollback()
        raise
    finally:
        if owns_conn:
            pg_conn.close()

    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Migrate BudgetBot SQLite data (users, transactions, budget_caps) into PostgreSQL."
    )
    parser.add_argument(
        "--sqlite",
        default=os.getenv("USERSTORE_SQLITE_PATH", "./_data/transactions.db"),
        help="Path to source SQLite database file",
    )
    parser.add_argument(
        "--postgres",
        default=os.getenv(
            "USERSTORE_POSTGRES_URL",
            "postgresql://postgres:postgres@localhost:5432/budgetbot",
        ),
        help="Target PostgreSQL connection URL",
    )
    args = parser.parse_args()

    print(f"[*] Source SQLite    : {args.sqlite}")
    print(f"[*] Target PostgreSQL: {args.postgres}")
    result = migrate_sqlite_to_postgres(args.sqlite, args.postgres)
    print(
        f"[OK] Migrated users={result['users_inserted']} (skipped {result['users_skipped']}), "
        f"transactions={result['transactions_inserted']} (skipped {result['transactions_skipped']}), "
        f"budget_caps={result['caps_upserted']}."
    )
    print("[i] Khoi dong lai backend va chat (hoac goi POST /rag/reindex) de dong bo ChromaDB.")
