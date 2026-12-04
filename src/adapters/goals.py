"""Savings goals store adapter — PostgreSQL for production, SQLite for fallback."""
import sqlite3
import uuid
from pathlib import Path

from src.config import config


def _use_postgres() -> bool:
    return config.userstore_backend == "postgres"


def _get_postgres_conn():
    import psycopg2
    if not config.userstore_postgres_url:
        raise ValueError("USERSTORE_POSTGRES_URL must be set for Postgres backend")
    conn = psycopg2.connect(config.userstore_postgres_url)
    conn.autocommit = True
    _ensure_postgres_table(conn)
    return conn


def _ensure_postgres_table(conn) -> None:
    with conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS savings_goals (
                id VARCHAR(64) PRIMARY KEY,
                user_id VARCHAR(64) NOT NULL,
                name VARCHAR(255) NOT NULL,
                target_amount NUMERIC(14, 2) NOT NULL CHECK (target_amount > 0),
                target_months INTEGER NOT NULL CHECK (target_months >= 1),
                monthly_required NUMERIC(14, 2) NOT NULL CHECK (monthly_required >= 0),
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
            );
            CREATE INDEX IF NOT EXISTS idx_savings_goals_user_id ON savings_goals(user_id);
            """
        )


def _get_sqlite_conn():
    db_path = config.userstore_sqlite_path
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS savings_goals (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            name TEXT NOT NULL,
            target_amount REAL NOT NULL,
            target_months INTEGER NOT NULL,
            monthly_required REAL NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    conn.commit()
    return conn


def list_goals(user_id: str) -> list[dict]:
    """List saved savings goals for a user, newest first."""
    if _use_postgres():
        conn = _get_postgres_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT id, name, target_amount, target_months, monthly_required, created_at
                    FROM savings_goals
                    WHERE user_id = %s
                    ORDER BY created_at DESC;
                    """,
                    (user_id,),
                )
                rows = cur.fetchall()
            return [
                {
                    "id": r[0],
                    "name": r[1],
                    "target_amount": float(r[2]),
                    "target_months": int(r[3]),
                    "monthly_required": float(r[4]),
                    "created_at": str(r[5]),
                }
                for r in rows
            ]
        finally:
            conn.close()

    conn = _get_sqlite_conn()
    try:
        cur = conn.execute(
            """
            SELECT id, name, target_amount, target_months, monthly_required, created_at
            FROM savings_goals
            WHERE user_id = ?
            ORDER BY created_at DESC
            """,
            (user_id,),
        )
        return [
            {
                "id": r[0],
                "name": r[1],
                "target_amount": float(r[2]),
                "target_months": int(r[3]),
                "monthly_required": float(r[4]),
                "created_at": str(r[5]),
            }
            for r in cur.fetchall()
        ]
    finally:
        conn.close()


def create_goal(
    user_id: str,
    name: str,
    target_amount: float,
    target_months: int,
) -> dict:
    """Create and persist a savings goal for a user."""
    clean_name = (name or "").strip()
    if not clean_name:
        raise ValueError("Goal name is required")
    if target_amount <= 0:
        raise ValueError("Target amount must be positive")
    if target_months < 1:
        raise ValueError("Target months must be at least 1")

    goal_id = f"goal_{uuid.uuid4().hex[:10]}"
    monthly_required = round(float(target_amount) / int(target_months), 2)

    if _use_postgres():
        conn = _get_postgres_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    INSERT INTO savings_goals (id, user_id, name, target_amount, target_months, monthly_required)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING created_at;
                    """,
                    (goal_id, user_id, clean_name, float(target_amount), int(target_months), monthly_required),
                )
                created_at = str(cur.fetchone()[0])
            return {
                "id": goal_id,
                "name": clean_name,
                "target_amount": float(target_amount),
                "target_months": int(target_months),
                "monthly_required": monthly_required,
                "created_at": created_at,
            }
        finally:
            conn.close()

    conn = _get_sqlite_conn()
    try:
        conn.execute(
            """
            INSERT INTO savings_goals (id, user_id, name, target_amount, target_months, monthly_required)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (goal_id, user_id, clean_name, float(target_amount), int(target_months), monthly_required),
        )
        conn.commit()
        cur = conn.execute("SELECT created_at FROM savings_goals WHERE id = ?", (goal_id,))
        row = cur.fetchone()
        created_at = str(row[0]) if row else ""
        return {
            "id": goal_id,
            "name": clean_name,
            "target_amount": float(target_amount),
            "target_months": int(target_months),
            "monthly_required": monthly_required,
            "created_at": created_at,
        }
    finally:
        conn.close()


def delete_goal(user_id: str, goal_id: str) -> bool:
    """Delete a savings goal belonging to a user."""
    if _use_postgres():
        conn = _get_postgres_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "DELETE FROM savings_goals WHERE user_id = %s AND id = %s;",
                    (user_id, goal_id),
                )
                return cur.rowcount > 0
        finally:
            conn.close()

    conn = _get_sqlite_conn()
    try:
        cur = conn.execute(
            "DELETE FROM savings_goals WHERE user_id = ? AND id = ?",
            (user_id, goal_id),
        )
        conn.commit()
        return cur.rowcount > 0
    finally:
        conn.close()
