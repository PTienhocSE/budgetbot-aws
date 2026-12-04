"""User repository for authentication and account management.
Supports PostgreSQL (Local/Production) and SQLite (Testing).
"""
import sqlite3
from pathlib import Path
from typing import Optional

from src.config import config


def _use_postgres() -> bool:
    return config.userstore_backend == "postgres"


def _get_postgres_conn():
    import psycopg2
    if not config.userstore_postgres_url:
        raise ValueError("USERSTORE_POSTGRES_URL must be set for Postgres backend")
    conn = psycopg2.connect(config.userstore_postgres_url)
    conn.autocommit = True
    return conn


def _get_sqlite_conn():
    db_path = config.userstore_sqlite_path
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            password_hash TEXT NOT NULL,
            email TEXT UNIQUE,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            updated_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
        """
    )
    cols = {r[1] for r in conn.execute("PRAGMA table_info(users)").fetchall()}
    if "email" not in cols and "id" in cols:
        conn.execute("ALTER TABLE users ADD COLUMN email TEXT")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email ON users(email)")
    if "is_active" not in cols and "id" in cols:
        conn.execute("ALTER TABLE users ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")
    conn.commit()
    return conn


def get_user_by_username(username: str) -> Optional[dict]:
    """Find user record by username."""
    if _use_postgres():
        conn = _get_postgres_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, username, full_name, password_hash, created_at FROM users WHERE username = %s;",
                    (username,),
                )
                row = cur.fetchone()
                if not row:
                    return None
                return {
                    "id": row[0],
                    "user_id": row[0],
                    "PK": row[0],
                    "username": row[1],
                    "full_name": row[2],
                    "password_hash": row[3],
                    "created_at": str(row[4]),
                }
        finally:
            conn.close()

    # SQLite fallback
    conn = _get_sqlite_conn()
    cur = conn.execute(
        "SELECT id, username, full_name, password_hash, created_at FROM users WHERE username = ?",
        (username,),
    )
    row = cur.fetchone()
    if not row:
        return None
    return {
        "id": row[0],
        "user_id": row[0],
        "PK": row[0],
        "username": row[1],
        "full_name": row[2],
        "password_hash": row[3],
        "created_at": str(row[4]),
    }


def get_user_by_id(user_id: str) -> Optional[dict]:
    """Find user record by primary key id."""
    if _use_postgres():
        conn = _get_postgres_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT id, username, full_name, password_hash, created_at FROM users WHERE id = %s;",
                    (user_id,),
                )
                row = cur.fetchone()
                if not row:
                    return None
                return {
                    "id": row[0],
                    "user_id": row[0],
                    "PK": row[0],
                    "username": row[1],
                    "full_name": row[2],
                    "password_hash": row[3],
                    "created_at": str(row[4]),
                }
        finally:
            conn.close()

    # SQLite fallback
    conn = _get_sqlite_conn()
    cur = conn.execute(
        "SELECT id, username, full_name, password_hash, created_at FROM users WHERE id = ?",
        (user_id,),
    )
    row = cur.fetchone()
    if not row:
        return None
    return {
        "id": row[0],
        "user_id": row[0],
        "PK": row[0],
        "username": row[1],
        "full_name": row[2],
        "password_hash": row[3],
        "created_at": str(row[4]),
    }


def create_user(user_id: str, username: str, full_name: str, password_hash: str) -> dict:
    """Insert a new user record. Raises ValueError if username already exists."""
    if get_user_by_username(username):
        raise ValueError("Username already taken")

    if _use_postgres():
        conn = _get_postgres_conn()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO users (id, username, full_name, password_hash) VALUES (%s, %s, %s, %s);",
                    (user_id, username, full_name, password_hash),
                )
        finally:
            conn.close()
    else:
        conn = _get_sqlite_conn()
        conn.execute(
            "INSERT INTO users (id, username, full_name, password_hash) VALUES (?, ?, ?, ?)",
            (user_id, username, full_name, password_hash),
        )
        conn.commit()

    return {"user_id": user_id, "username": username, "full_name": full_name}

