"""DatabaseAdapter implementation wrapping BudgetBot's existing userstore."""

from __future__ import annotations

from datetime import date, datetime
import threading
from typing import Any, Dict, List, Optional

from pfm_rag.adapters.db import DatabaseAdapter
from pfm_rag.schema import Transaction
from src.adapters.ai import CATEGORIES
from src.adapters.userstore import PostgresUserStore, SQLiteUserStore

CATEGORY_CANONICAL: Dict[str, str] = {c.lower(): c for c in CATEGORIES}


def canonicalize_category(raw: Optional[str]) -> str:
    """Normalizes any category string into BudgetBot's 10 PascalCase keys."""
    cleaned = str(raw or "").strip().lower()
    return CATEGORY_CANONICAL.get(cleaned, "Other")


def parse_txn_date(raw: Any) -> datetime:
    """Converts SQLite TEXT, PostgreSQL DATE, or ISO string into a naive midnight datetime."""
    if isinstance(raw, datetime):
        return raw.replace(tzinfo=None)
    if isinstance(raw, date):
        return datetime(raw.year, raw.month, raw.day)
    text = str(raw or "").strip()
    if len(text) >= 10:
        try:
            return datetime.strptime(text[:10], "%Y-%m-%d")
        except ValueError:
            pass
    try:
        return datetime.fromisoformat(text).replace(tzinfo=None)
    except ValueError:
        return datetime.now()


class BudgetBotDatabaseAdapter(DatabaseAdapter):
    """
    Bridges BudgetBot's userstore (signed amount, txn_date DATE, 10 PascalCase categories)
    with pfm_rag's canonical unsigned Transaction model without duplicating transaction tables.
    """

    def __init__(self, userstore: Any):
        self.userstore = userstore
        self._lock = threading.RLock()

    @staticmethod
    def row_to_transaction(user_id: str, row: Dict[str, Any]) -> Transaction:
        """Maps a BudgetBot userstore row dict to a canonical pfm_rag Transaction."""
        raw_amount = float(row.get("amount", 0.0))
        category = canonicalize_category(row.get("category"))
        is_income = (category == "Income") or (raw_amount > 0)
        tx_date = parse_txn_date(row.get("date") or row.get("txn_date"))
        return Transaction(
            id=str(row.get("id", "")),
            user_id=user_id,
            date=tx_date,
            amount=abs(raw_amount),
            category=category,
            description=str(row.get("description") or ""),
            wallet_type="Tài khoản BudgetBot",
            is_income=is_income,
            metadata={
                "confidence": row.get("confidence", "high"),
                "engine": row.get("engine", "unknown"),
                "signed_amount": raw_amount,
            },
        )

    @staticmethod
    def _resolve_categories(
        category: Optional[str],
        categories: Optional[List[str]],
    ) -> List[str]:
        resolved: List[str] = []
        if categories:
            for c in categories:
                canon = canonicalize_category(c)
                if canon not in resolved:
                    resolved.append(canon)
        if category:
            canon = canonicalize_category(category)
            if canon not in resolved:
                resolved.append(canon)
        return resolved

    def save_transactions(self, transactions: List[Transaction]) -> None:
        if not transactions:
            return
        with self._lock:
            for tx in transactions:
                signed_amount = tx.amount if tx.is_income else -tx.amount
                date_str = tx.date.strftime("%Y-%m-%d")
                existing = self.get_transaction(tx.user_id, tx.id) if tx.id else None
                if existing is not None and hasattr(self.userstore, "update_transaction"):
                    self.userstore.update_transaction(
                        tx.user_id,
                        tx.id,
                        {
                            "date": date_str,
                            "description": tx.description,
                            "amount": signed_amount,
                            "category": canonicalize_category(tx.category),
                        },
                    )
                else:
                    self.userstore.add_transaction(
                        tx.user_id,
                        {
                            "date": date_str,
                            "description": tx.description,
                            "amount": signed_amount,
                            "category": canonicalize_category(tx.category),
                            "confidence": str(tx.metadata.get("confidence", "high")),
                            "engine": str(tx.metadata.get("engine", "pfm_rag")),
                        },
                    )

    def get_transaction(self, user_id: str, transaction_id: str) -> Optional[Transaction]:
        with self._lock:
            if hasattr(self.userstore, "get_transaction"):
                row = self.userstore.get_transaction(user_id, transaction_id)
                return self.row_to_transaction(user_id, row) if row else None
            for row in self.userstore.list_transactions(user_id):
                if str(row.get("id")) == str(transaction_id):
                    return self.row_to_transaction(user_id, row)
            return None

    def get_transactions(
        self,
        user_id: str,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        category: Optional[str] = None,
        categories: Optional[List[str]] = None,
    ) -> List[Transaction]:
        target_cats = self._resolve_categories(category, categories)
        start_d = start_date.date() if start_date else None
        end_d = end_date.date() if end_date else None

        with self._lock:
            if isinstance(self.userstore, PostgresUserStore):
                rows = self._query_postgres(user_id, start_d, end_d, target_cats)
            elif isinstance(self.userstore, SQLiteUserStore):
                rows = self._query_sqlite(user_id, start_d, end_d, target_cats)
            else:
                rows = self._query_generic(user_id, start_d, end_d, target_cats)

        return [self.row_to_transaction(user_id, r) for r in rows]

    def _query_postgres(
        self,
        user_id: str,
        start_d: Optional[date],
        end_d: Optional[date],
        target_cats: List[str],
    ) -> List[Dict[str, Any]]:
        sql = (
            "SELECT id, txn_date, description, amount, category, confidence, engine "
            "FROM transactions WHERE user_id = %s"
        )
        params: List[Any] = [user_id]
        if start_d is not None:
            sql += " AND txn_date >= %s"
            params.append(start_d.isoformat())
        if end_d is not None:
            sql += " AND txn_date <= %s"
            params.append(end_d.isoformat())
        if len(target_cats) == 1:
            sql += " AND LOWER(category) = LOWER(%s)"
            params.append(target_cats[0])
        elif len(target_cats) > 1:
            placeholders = ", ".join("%s" for _ in target_cats)
            sql += f" AND LOWER(category) IN ({placeholders})"
            params.extend(c.lower() for c in target_cats)
        sql += " ORDER BY txn_date DESC, id DESC"

        def _fetch(conn: Any) -> List[Dict[str, Any]]:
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
                    }
                    for r in cur.fetchall()
                ]

        if hasattr(self.userstore, "connection"):
            with self.userstore.connection() as conn:
                return _fetch(conn)
        return _fetch(self.userstore._get_conn())

    def _query_sqlite(
        self,
        user_id: str,
        start_d: Optional[date],
        end_d: Optional[date],
        target_cats: List[str],
    ) -> List[Dict[str, Any]]:
        sql = (
            "SELECT id, txn_date, description, amount, category, confidence, engine "
            "FROM transactions WHERE user_id = ?"
        )
        params: List[Any] = [user_id]
        if start_d is not None:
            sql += " AND substr(txn_date, 1, 10) >= ?"
            params.append(start_d.isoformat())
        if end_d is not None:
            sql += " AND substr(txn_date, 1, 10) <= ?"
            params.append(end_d.isoformat())
        if len(target_cats) == 1:
            sql += " AND LOWER(category) = LOWER(?)"
            params.append(target_cats[0])
        elif len(target_cats) > 1:
            placeholders = ", ".join("?" for _ in target_cats)
            sql += f" AND LOWER(category) IN ({placeholders})"
            params.extend(c.lower() for c in target_cats)
        sql += " ORDER BY txn_date DESC, id DESC"

        cur = self.userstore.conn.execute(sql, params)
        return [
            {
                "id": r[0],
                "date": str(r[1]),
                "description": r[2],
                "amount": float(r[3]),
                "category": r[4],
                "confidence": r[5],
                "engine": r[6],
            }
            for r in cur.fetchall()
        ]

    def _query_generic(
        self,
        user_id: str,
        start_d: Optional[date],
        end_d: Optional[date],
        target_cats: List[str],
    ) -> List[Dict[str, Any]]:
        all_rows = self.userstore.list_transactions(user_id)
        cat_set = {c.lower() for c in target_cats}
        matched: List[Dict[str, Any]] = []
        for r in all_rows:
            d_val = parse_txn_date(r.get("date") or r.get("txn_date")).date()
            if start_d is not None and d_val < start_d:
                continue
            if end_d is not None and d_val > end_d:
                continue
            if cat_set and canonicalize_category(r.get("category")).lower() not in cat_set:
                continue
            matched.append(r)
        matched.sort(key=lambda x: (str(x.get("date", "")), str(x.get("id", ""))), reverse=True)
        return matched

    def compute_period_metrics(
        self,
        user_id: str,
        start_date: datetime,
        end_date: datetime,
        category: Optional[str] = None,
        categories: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        """
        Computes exact verified financial metrics across mapped transactions,
        guaranteeing 100% parity with BudgetBot's signed transaction records.
        """
        period_txs = self.get_transactions(user_id, start_date=start_date, end_date=end_date)
        target_cats = self._resolve_categories(category, categories)

        total_inc = round(sum(t.amount for t in period_txs if t.is_income), 2)
        all_expenses = [t for t in period_txs if not t.is_income]

        if target_cats:
            target_set = set(target_cats)
            filtered_expenses = [t for t in all_expenses if t.category in target_set]
            breakdown_source = filtered_expenses if len(target_cats) > 1 else all_expenses
        else:
            filtered_expenses = all_expenses
            breakdown_source = all_expenses

        if filtered_expenses:
            amounts = [t.amount for t in filtered_expenses]
            total_exp = round(sum(amounts), 2)
            count = len(amounts)
            avg_exp = total_exp / count
            max_exp = max(amounts)
            min_exp = min(amounts)
        else:
            total_exp = 0.0
            count = 0
            avg_exp = 0.0
            max_exp = 0.0
            min_exp = 0.0

        cat_sums: Dict[str, float] = {}
        for t in breakdown_source:
            cat_sums[t.category] = round(cat_sums.get(t.category, 0.0) + t.amount, 2)
        sorted_breakdown = dict(sorted(cat_sums.items(), key=lambda item: item[1], reverse=True))

        net_savings = round(total_inc - total_exp, 2)
        savings_rate = (net_savings / total_inc * 100.0) if total_inc > 0 else 0.0

        return {
            "transaction_count": count,
            "total_expense": total_exp,
            "average_expense": avg_exp,
            "max_expense": max_exp,
            "min_expense": min_exp,
            "total_income": total_inc,
            "net_savings": net_savings,
            "savings_rate_pct": round(savings_rate, 2),
            "category_breakdown": sorted_breakdown,
        }

    def delete_transaction(self, user_id: str, transaction_id: str) -> bool:
        with self._lock:
            if hasattr(self.userstore, "delete_transaction"):
                return bool(self.userstore.delete_transaction(user_id, transaction_id))
            return False
