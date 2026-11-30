"""
Structured Aggregation Engine for Personal Finance Data.
Implements ADR 0001: Aggregated Chunking Strategy to eliminate numerical hallucinations.
"""

from __future__ import annotations
from collections import defaultdict
from typing import Dict, List, Tuple
from pfm_rag.schema import AggregatedChunk, Transaction


def format_currency_vn(amount: float) -> str:
    """Format floating point numbers into standard Vietnamese currency string."""
    return f"{amount:,.0f} VNĐ".replace(",", ".")


class AggregationEngine:
    """
    Synthesizes transaction datasets into structured semantic chunks containing verified mathematical facts.
    """

    @staticmethod
    def generate_category_chunk(
        user_id: str,
        period: str,
        category: str,
        transactions: List[Transaction]
    ) -> AggregatedChunk:
        """
        Creates a Monthly Category-Level Chunk with exact SQL-grade metrics.
        """
        txs = [t for t in transactions if not t.is_income]
        if not txs:
            text = f"Tháng {period} – Danh mục {category}: 0 giao dịch, tổng chi tiêu 0 VNĐ."
            metrics = {
                "transaction_count": 0,
                "total_amount": 0.0,
                "average_amount": 0.0,
                "max_amount": 0.0,
                "min_amount": 0.0,
            }
            return AggregatedChunk(
                id=f"{user_id}:{period}:{category.replace(' ', '_').lower()}",
                user_id=user_id,
                chunk_type="category",
                period=period,
                category=category,
                text_content=text,
                metrics=metrics,
                transaction_ids=[],
            )

        count = len(txs)
        total = sum(t.amount for t in txs)
        avg = total / count
        max_tx = max(txs, key=lambda t: t.amount)
        min_tx = min(txs, key=lambda t: t.amount)

        # Highlight top 3 highest transactions
        top_txs = sorted(txs, key=lambda t: t.amount, reverse=True)[:3]
        highlights = ", ".join(
            f"'{t.description or category}' ({format_currency_vn(t.amount)} vào ngày {t.date.strftime('%d/%m')})"
            for t in top_txs
        )

        text = (
            f"Tháng {period} – Danh mục {category}: {count} giao dịch, tổng chi tiêu {format_currency_vn(total)}, "
            f"trung bình {format_currency_vn(avg)}/giao dịch. "
            f"Giao dịch lớn nhất là {format_currency_vn(max_tx.amount)} cho '{max_tx.description or category}' vào ngày {max_tx.date.strftime('%d/%m/%Y')}. "
            f"Giao dịch nhỏ nhất là {format_currency_vn(min_tx.amount)}. "
            f"Các khoản chi tiêu tiêu biểu: {highlights}."
        )

        metrics = {
            "transaction_count": count,
            "total_amount": total,
            "average_amount": avg,
            "max_amount": max_tx.amount,
            "min_amount": min_tx.amount,
            "top_description": max_tx.description,
            "top_date": max_tx.date.isoformat(),
        }

        return AggregatedChunk(
            id=f"{user_id}:{period}:{category.replace(' ', '_').lower()}",
            user_id=user_id,
            chunk_type="category",
            period=period,
            category=category,
            text_content=text,
            metrics=metrics,
            transaction_ids=[t.id for t in txs],
        )

    @staticmethod
    def generate_overview_chunk(
        user_id: str,
        period: str,
        transactions: List[Transaction]
    ) -> AggregatedChunk:
        """
        Creates a Monthly Overall Summary Chunk containing macro-financial health indicators.
        """
        incomes = [t for t in transactions if t.is_income]
        expenses = [t for t in transactions if not t.is_income]

        total_income = sum(t.amount for t in incomes)
        total_expense = sum(t.amount for t in expenses)
        net_savings = total_income - total_expense
        savings_rate = (net_savings / total_income * 100) if total_income > 0 else 0.0

        # Category distribution
        cat_sums: Dict[str, float] = defaultdict(float)
        for t in expenses:
            cat_sums[t.category] += t.amount

        sorted_cats = sorted(cat_sums.items(), key=lambda item: item[1], reverse=True)
        cat_breakdown_texts = []
        for cat, cat_tot in sorted_cats:
            pct = (cat_tot / total_expense * 100) if total_expense > 0 else 0.0
            cat_breakdown_texts.append(f"{cat} ({format_currency_vn(cat_tot)}, {pct:.1f}%)")

        breakdown_str = "; ".join(cat_breakdown_texts) if cat_breakdown_texts else "Chưa có chi tiêu."
        top_category_name = sorted_cats[0][0] if sorted_cats else "Không có"

        text = (
            f"Tổng kết tài chính Tháng {period}: Tổng thu {format_currency_vn(total_income)}, "
            f"Tổng chi {format_currency_vn(total_expense)}, "
            f"Số dư tiết kiệm {format_currency_vn(net_savings)} (Tỷ lệ tiết kiệm {savings_rate:.1f}%). "
            f"Cơ cấu chi tiêu: {breakdown_str}. "
            f"Danh mục chiếm tỷ trọng lớn nhất là {top_category_name}."
        )

        metrics = {
            "total_income": total_income,
            "total_expense": total_expense,
            "net_savings": net_savings,
            "savings_rate_pct": savings_rate,
            "category_breakdown": dict(cat_sums),
            "top_category": top_category_name,
        }

        return AggregatedChunk(
            id=f"{user_id}:{period}:overview",
            user_id=user_id,
            chunk_type="overview",
            period=period,
            category=None,
            text_content=text,
            metrics=metrics,
            transaction_ids=[t.id for t in transactions],
        )

    @classmethod
    def aggregate_month(
        cls,
        user_id: str,
        period: str,
        month_transactions: List[Transaction]
    ) -> List[AggregatedChunk]:
        """
        Generates both Category Chunks and the Overview Chunk for a specific month.
        """
        chunks: List[AggregatedChunk] = []
        # 1. Overview chunk
        chunks.append(cls.generate_overview_chunk(user_id, period, month_transactions))

        # 2. Group expenses by category
        cat_groups: Dict[str, List[Transaction]] = defaultdict(list)
        for t in month_transactions:
            if not t.is_income:
                cat_groups[t.category].append(t)

        for cat, cat_txs in cat_groups.items():
            chunks.append(cls.generate_category_chunk(user_id, period, cat, cat_txs))

        return chunks

    @classmethod
    def aggregate_all(
        cls,
        user_id: str,
        transactions: List[Transaction]
    ) -> List[AggregatedChunk]:
        """
        Groups all transactions by month and generates all aggregated chunks.
        """
        month_groups: Dict[str, List[Transaction]] = defaultdict(list)
        for t in transactions:
            period = t.date.strftime("%Y-%m")
            month_groups[period].append(t)

        all_chunks: List[AggregatedChunk] = []
        for period, period_txs in month_groups.items():
            all_chunks.extend(cls.aggregate_month(user_id, period, period_txs))

        return all_chunks
