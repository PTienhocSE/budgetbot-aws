"""
High-Level Facade Engine for Personal Finance RAG (BudgetBot).
Implements ADR 0004, ADR 0008, ADR 0010, ADR 0012, ADR 0014, and ADR 0015.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime
import inspect
import logging
import os
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from pfm_rag.adapters.db import DatabaseAdapter, SQLiteDatabaseAdapter
from pfm_rag.adapters.providers import (
    EmbeddingProvider,
    LangChainLLMProvider,
    LLMProvider,
    MockEmbeddingProvider,
    MockLLMProvider,
    OpenAIEmbeddingProvider,
    OpenAILLMProvider,
    ProviderError,
    SentenceTransformerEmbeddingProvider,
)
from pfm_rag.adapters.vector import (
    ChromaVectorAdapter,
    VectorDimensionMismatchError,
    VectorStoreAdapter,
)
from pfm_rag.aggregator import AggregationEngine, format_currency_vn
from pfm_rag.anomaly import AnomalyDetector
from pfm_rag.normalizer import VietnameseNormalizer, get_month_range
from pfm_rag.schema import (
    AggregatedChunk,
    AnomalyReport,
    BudgetResponse,
    NormalizedQuery,
    Transaction,
)
from pfm_rag.verification import FaithfulnessVerifier

logger = logging.getLogger(__name__)


def _parse_period_key(period: str) -> Tuple[int, int]:
    parts = period.split("-")
    if len(parts) != 2:
        raise ValueError(f"Invalid period '{period}'. Expected 'YYYY-MM'.")
    year, month = int(parts[0]), int(parts[1])
    if not (1 <= month <= 12):
        raise ValueError(f"Invalid month in period '{period}'. Expected 01..12.")
    return year, month


def _category_chunk_id(user_id: str, period: str, category: str) -> str:
    return f"{user_id}:{period}:{category.replace(' ', '_').lower()}"


def _is_monthly_period_key(period_key: str) -> bool:
    return len(period_key) == 7 and period_key[4] == "-" and period_key[:4].isdigit() and period_key[5:].isdigit()


class BudgetRAGEngine:
    """
    Unified entrypoint for personal expense RAG, anomaly detection, and verification.
    """

    def __init__(
        self,
        db_adapter: Optional[DatabaseAdapter] = None,
        vector_adapter: Optional[VectorStoreAdapter] = None,
        llm_provider: Optional[LLMProvider] = None,
        embedding_provider: Optional[EmbeddingProvider] = None,
        normalizer: Optional[VietnameseNormalizer] = None,
        anomaly_detector: Optional[AnomalyDetector] = None,
        reference_time: Optional[datetime] = None,
        allow_mock_fallback: Optional[bool] = None,
        budget_caps_provider: Optional[Callable[[str], Dict[str, float]]] = None,
    ):
        self.normalizer = normalizer or VietnameseNormalizer(reference_time=reference_time)
        self.anomaly_detector = anomaly_detector or AnomalyDetector()
        self.db = db_adapter or SQLiteDatabaseAdapter()
        self.budget_caps_provider = budget_caps_provider

        if allow_mock_fallback is None:
            allow_mock_fallback = os.getenv("PFM_RAG_ALLOW_MOCK", "true").strip().lower() not in (
                "0",
                "false",
                "no",
            )

        has_openai = bool(os.getenv("OPENAI_API_KEY"))
        llm_base_url = (os.getenv("PFM_RAG_LLM_BASE_URL") or os.getenv("OPENAI_BASE_URL") or "").strip()
        llm_provider_env = (os.getenv("PFM_RAG_LLM_PROVIDER") or "").strip().lower()
        has_gemini = bool((os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip())
        has_ollama = llm_provider_env == "ollama" or bool((os.getenv("OLLAMA_BASE_URL") or "").strip())
        has_llm_backend = bool(
            has_openai
            or (os.getenv("PFM_RAG_LLM_API_KEY") or "").strip()
            or llm_base_url
            or has_gemini
            or has_ollama
        )
        emb_backend = os.getenv("PFM_RAG_EMBEDDING_PROVIDER", "").strip().lower()
        emb_base_url = (os.getenv("PFM_RAG_EMBEDDING_BASE_URL") or "").strip()
        emb_device = (os.getenv("PFM_RAG_EMBEDDING_DEVICE") or "").strip() or None

        if embedding_provider:
            self.embedding_provider = embedding_provider
        elif emb_backend == "local":
            local_model = (
                (os.getenv("PFM_RAG_EMBEDDING_MODEL") or "").strip()
                or SentenceTransformerEmbeddingProvider.DEFAULT_MODEL
            )
            self.embedding_provider = SentenceTransformerEmbeddingProvider(
                model_name=local_model,
                device=emb_device,
            )
        elif emb_base_url or has_openai:
            self.embedding_provider = OpenAIEmbeddingProvider()
        elif allow_mock_fallback:
            logger.warning(
                "No embedding backend configured; falling back to MockEmbeddingProvider. "
                "Set PFM_RAG_EMBEDDING_BASE_URL, OPENAI_API_KEY, PFM_RAG_EMBEDDING_PROVIDER=local, "
                "or pass an EmbeddingProvider for production use."
            )
            self.embedding_provider = MockEmbeddingProvider()
        else:
            raise ValueError(
                "OPENAI_API_KEY, PFM_RAG_EMBEDDING_BASE_URL, or PFM_RAG_EMBEDDING_PROVIDER=local "
                "is required when allow_mock_fallback=False and no embedding_provider is supplied."
            )

        if llm_provider:
            self.llm = llm_provider
        elif has_llm_backend:
            if llm_provider_env == "openai_raw":
                self.llm = OpenAILLMProvider()
            else:
                self.llm = LangChainLLMProvider.from_env()
        elif allow_mock_fallback:
            logger.warning(
                "No LLM backend configured; falling back to MockLLMProvider. "
                "Set PFM_RAG_LLM_BASE_URL, OPENAI_API_KEY, GEMINI_API_KEY, or pass an LLMProvider for production use."
            )
            self.llm = MockLLMProvider()
        else:
            raise ValueError(
                "OPENAI_API_KEY, GEMINI_API_KEY, PFM_RAG_LLM_BASE_URL, or PFM_RAG_LLM_PROVIDER "
                "is required when allow_mock_fallback=False and no llm_provider is supplied."
            )

        if vector_adapter:
            self.vector_store = vector_adapter
        else:
            self.vector_store = ChromaVectorAdapter(embedding_provider=self.embedding_provider)

    @property
    def reference_time(self) -> datetime:
        return self.normalizer.reference_time

    @property
    def is_using_mock_llm(self) -> bool:
        return isinstance(self.llm, MockLLMProvider)

    @property
    def is_using_mock_embeddings(self) -> bool:
        return isinstance(self.embedding_provider, MockEmbeddingProvider)

    def _reindex_period(
        self,
        user_id: str,
        period: str,
        touched_categories: Optional[Set[str]] = None,
    ) -> None:
        """
        ADR 0004 & ADR 0015 targeted incremental re-indexing:
        Recomputes and re-embeds ONLY the Monthly Overview chunk and the specific
        affected Monthly Category chunks from the authoritative relational store,
        deleting any category/overview chunk whose transactions became empty.
        """
        year, month = _parse_period_key(period)
        month_start, month_end = get_month_range(year, month)
        month_txs = self.db.get_transactions(user_id, start_date=month_start, end_date=month_end)

        if not month_txs:
            self.vector_store.delete_chunk(user_id, f"{user_id}:{period}:overview")
            if touched_categories:
                for cat in touched_categories:
                    self.vector_store.delete_chunk(user_id, _category_chunk_id(user_id, period, cat))
            return

        if touched_categories is None:
            # Full month aggregation (e.g., unknown touched set)
            month_chunks = AggregationEngine.aggregate_month(user_id, period, month_txs)
            self.vector_store.upsert_chunks(user_id, month_chunks)
            return

        # Targeted update: Overview chunk + ONLY touched expense categories
        chunks_to_upsert: List[AggregatedChunk] = [
            AggregationEngine.generate_overview_chunk(user_id, period, month_txs)
        ]
        expense_by_cat: Dict[str, List[Transaction]] = defaultdict(list)
        for tx in month_txs:
            if not tx.is_income:
                expense_by_cat[tx.category].append(tx)

        for cat in touched_categories:
            cat_txs = expense_by_cat.get(cat, [])
            if cat_txs:
                chunks_to_upsert.append(
                    AggregationEngine.generate_category_chunk(user_id, period, cat, cat_txs)
                )
            else:
                self.vector_store.delete_chunk(user_id, _category_chunk_id(user_id, period, cat))

        self.vector_store.upsert_chunks(user_id, chunks_to_upsert)

    def reindex_period(
        self,
        user_id: str,
        period: str,
        touched_categories: Optional[Set[str]] = None,
    ) -> None:
        """
        Public wrapper triggering incremental re-indexing for a specific YYYY-MM period
        from the authoritative relational database store.
        """
        self._reindex_period(user_id, period, touched_categories=touched_categories)

    def reindex_user(self, user_id: str) -> int:
        """
        Rebuilds all monthly overview and category vector chunks for a user
        directly from the relational database store.
        """
        txs = self.db.get_transactions(user_id)
        if not txs:
            return 0
        chunks = AggregationEngine.aggregate_all(user_id, txs)
        if not chunks:
            return 0
        self.vector_store.upsert_chunks(user_id, chunks)
        return len(chunks)

    def sync_transactions(self, user_id: str, transactions: List[Transaction]) -> int:
        """
        Saves transactions to the relational store and incrementally re-indexes ONLY
        the affected monthly overview and category chunks from full persisted state.
        """
        if not transactions:
            return 0

        for tx in transactions:
            if tx.user_id != user_id:
                raise ValueError(
                    f"Transaction '{tx.id}' has user_id='{tx.user_id}', expected '{user_id}'."
                )

        touched_by_period: Dict[str, Set[str]] = defaultdict(set)

        for tx in transactions:
            new_period = tx.date.strftime("%Y-%m")
            if not tx.is_income:
                touched_by_period[new_period].add(tx.category)
            else:
                # Ensure overview chunk is still updated for income-only mutations
                touched_by_period.setdefault(new_period, set())

            existing = self.db.get_transaction(user_id, tx.id)
            if existing is not None:
                old_period = existing.date.strftime("%Y-%m")
                touched_by_period.setdefault(old_period, set())
                if not existing.is_income and (
                    old_period != new_period
                    or existing.category != tx.category
                    or tx.is_income
                ):
                    touched_by_period[old_period].add(existing.category)

        # 1. Persist to relational DB
        self.db.save_transactions(transactions)

        # 2. Incrementally re-index only affected periods & categories
        for period in sorted(touched_by_period.keys()):
            self._reindex_period(
                user_id,
                period,
                touched_categories=touched_by_period[period],
            )

        return len(transactions)

    def handle_category_correction(
        self,
        user_id: str,
        transaction_id: str,
        new_category: str,
        old_category: Optional[str] = None,
    ) -> bool:
        """
        ADR 0015 Event hook for Smart Input feedback loop: updates category and triggers
        targeted incremental re-indexing of ONLY the old category, new category, and overview chunks.
        Returns True if updated, False if the transaction was not found.
        """
        target = self.db.get_transaction(user_id, transaction_id)
        if not target:
            return False

        actual_old_cat = target.category
        if actual_old_cat == new_category and (old_category is None or old_category == new_category):
            return True

        target.category = new_category
        self.db.save_transactions([target])

        period = target.date.strftime("%Y-%m")
        touched: Set[str] = set()
        if not target.is_income:
            touched.add(actual_old_cat)
            touched.add(new_category)
            if old_category:
                touched.add(old_category)

        self._reindex_period(user_id, period, touched_categories=touched)
        return True

    def delete_transaction(self, user_id: str, transaction_id: str) -> bool:
        """
        Deletes a transaction from the relational store and updates/cleans up affected vector chunks.
        Returns True if deleted, False if not found.
        """
        target = self.db.get_transaction(user_id, transaction_id)
        if not target:
            return False

        deleted = self.db.delete_transaction(user_id, transaction_id)
        if not deleted:
            return False

        period = target.date.strftime("%Y-%m")
        touched = {target.category} if not target.is_income else set()
        self._reindex_period(user_id, period, touched_categories=touched)
        return True

    def detect_anomalies(self, user_id: str, period: Optional[str] = None) -> List[AnomalyReport]:
        """
        Identifies unusual spending using statistical category baselines.
        """
        if period:
            year, month = _parse_period_key(period)
            start_date, end_date = get_month_range(year, month)
            txs = self.db.get_transactions(user_id, start_date=start_date, end_date=end_date)
        else:
            txs = self.db.get_transactions(user_id)
        return self.anomaly_detector.detect_anomalies(txs)

    @staticmethod
    def _partition_categories(
        target_categories: List[str],
    ) -> Tuple[Optional[List[str]], bool]:
        """Splits normalized target categories into expense filters vs income-only intent."""
        if not target_categories:
            return None, False
        expense_cats = [
            c for c in target_categories if c.strip().lower() not in ("income", "thu nhập", "lương")
        ]
        if expense_cats:
            return expense_cats, False
        return None, True

    def _safe_embed_query(self, query_text: str) -> Tuple[Optional[List[float]], bool]:
        """Pre-embeds a query once for multi-scope lookups; skips if store is empty or embedding fails."""
        collection = getattr(self.vector_store, "collection", None)
        if collection is not None and hasattr(collection, "count"):
            try:
                if collection.count() == 0:
                    return None, True
            except Exception:
                pass
        try:
            return self.embedding_provider.embed_text(query_text), False
        except ProviderError as exc:
            logger.warning(
                "Non-fatal query embedding failure (continuing with SQL-verified metrics): %s",
                exc,
            )
            return None, True

    def _safe_vector_query(
        self,
        user_id: str,
        query_text: str,
        *,
        top_k: int = 4,
        category: Optional[str] = None,
        period: Optional[str] = None,
        categories: Optional[List[str]] = None,
        query_embedding: Optional[List[float]] = None,
    ) -> List[AggregatedChunk]:
        """Queries ChromaDB while letting SQL-verified paths succeed if remote embeddings fail."""
        kwargs: Dict[str, Any] = {
            "top_k": top_k,
            "category": category,
            "period": period,
            "categories": categories,
        }
        try:
            sig = inspect.signature(self.vector_store.query)
            if query_embedding is not None and "query_embedding" in sig.parameters:
                kwargs["query_embedding"] = query_embedding
        except (TypeError, ValueError):
            pass

        try:
            return self.vector_store.query(user_id, query_text, **kwargs)
        except VectorDimensionMismatchError:
            raise
        except ProviderError as exc:
            logger.warning(
                "Non-fatal vector retrieval failure (continuing with SQL-verified metrics): %s",
                exc,
            )
            return []

    def _build_comparative_context(
        self,
        user_id: str,
        norm_query: NormalizedQuery,
    ) -> Tuple[str, Dict[str, Any], List[Transaction]]:
        """
        ADR 0008: Executes multi-period (2..N) deterministic SQL aggregation and retrieves comparative chunks.
        """
        scopes = norm_query.temporal_scopes
        target_cats, is_income_query = self._partition_categories(norm_query.target_categories)
        target_cat_single = target_cats[0] if target_cats and len(target_cats) == 1 else None

        period_metrics_list: List[Tuple[Any, Dict[str, Any]]] = []
        all_chunks: List[AggregatedChunk] = []
        evidence: List[Transaction] = []

        per_period_evidence_limit = max(3, 10 // max(1, len(scopes)))
        query_embedding, skip_vector = self._safe_embed_query(norm_query.original_query)

        for scope in scopes:
            m = self.db.compute_period_metrics(
                user_id, scope.start_date, scope.end_date, categories=target_cats
            )
            period_metrics_list.append((scope, m))

            if not skip_vector:
                vector_period = scope.period_key if _is_monthly_period_key(scope.period_key) else None
                all_chunks.extend(
                    self._safe_vector_query(
                        user_id,
                        norm_query.original_query,
                        top_k=2,
                        categories=target_cats,
                        period=vector_period,
                        query_embedding=query_embedding,
                    )
                )
            period_txs = self.db.get_transactions(
                user_id, scope.start_date, scope.end_date, categories=target_cats
            )
            if is_income_query:
                income_txs = [t for t in period_txs if t.is_income]
                evidence.extend((income_txs or period_txs)[:per_period_evidence_limit])
            else:
                evidence.extend(period_txs[:per_period_evidence_limit])

        # Primary delta between first two scopes (newest vs previous) for backward compatibility
        scope_a, metrics_a = period_metrics_list[0]
        scope_b, metrics_b = period_metrics_list[1]
        metric_key = "total_income" if is_income_query else "total_expense"
        tot_a = metrics_a[metric_key]
        tot_b = metrics_b[metric_key]
        diff = tot_a - tot_b
        pct_change = (diff / tot_b * 100) if tot_b > 0 else 0.0

        comparative_metrics: Dict[str, Any] = {
            "difference_amount": diff,
            "percentage_change": round(pct_change, 2),
            "target_category": "Income" if is_income_query else target_cat_single,
            "target_categories": norm_query.target_categories or [],
            "periods_summary": [],
        }

        context_lines = ["### SỐ LIỆU ĐỐI CHIẾU ĐA KỲ XÁC THỰC (VERIFIED MULTI-PERIOD METRICS):"]
        for idx, (scope, m) in enumerate(period_metrics_list):
            comparative_metrics[f"period_{scope.period_key}"] = m
            period_entry: Dict[str, Any] = {
                "period_key": scope.period_key,
                "label": scope.label,
                "total_expense": m["total_expense"],
                "transaction_count": m["transaction_count"],
                "total_income": m["total_income"],
                "net_savings": m["net_savings"],
            }
            if idx + 1 < len(period_metrics_list):
                next_tot = period_metrics_list[idx + 1][1][metric_key]
                step_diff = m[metric_key] - next_tot
                step_pct = (step_diff / next_tot * 100) if next_tot > 0 else 0.0
                period_entry["delta_vs_next"] = step_diff
                period_entry["pct_vs_next"] = round(step_pct, 2)
            comparative_metrics["periods_summary"].append(period_entry)

            if is_income_query:
                context_lines.append(
                    f"- {scope.label}: Tổng thu nhập {format_currency_vn(m['total_income'])} "
                    f"(Tổng chi {format_currency_vn(m['total_expense'])})"
                )
            else:
                context_lines.append(
                    f"- {scope.label}: Tổng chi tiêu {format_currency_vn(m['total_expense'])} "
                    f"({m['transaction_count']} giao dịch)"
                )

        context_lines.append(
            f"- Chênh lệch ({scope_a.label} so với {scope_b.label}): "
            f"{format_currency_vn(diff)} (Tăng/giảm {pct_change:+.2f}%)"
        )
        context_lines.extend(["", "### CÁC TÓM TẮT TRÍCH XUẤT TỪ VECTOR STORE:"])

        seen_chunk_ids: Set[str] = set()
        for c in all_chunks:
            if c.id not in seen_chunk_ids:
                context_lines.append(f"- {c.text_content}")
                seen_chunk_ids.add(c.id)

        return "\n".join(context_lines), comparative_metrics, evidence

    def _build_standard_context(
        self,
        user_id: str,
        norm_query: NormalizedQuery,
    ) -> Tuple[str, Dict[str, Any], List[Transaction]]:
        """
        Executes single-period deterministic SQL aggregation and retrieves contextual chunks.
        """
        primary_scope = norm_query.temporal_scopes[0]
        target_cats, is_income_query = self._partition_categories(norm_query.target_categories)

        metrics = self.db.compute_period_metrics(
            user_id, primary_scope.start_date, primary_scope.end_date, categories=target_cats
        )

        vector_period = (
            primary_scope.period_key
            if not target_cats and _is_monthly_period_key(primary_scope.period_key)
            else None
        )
        chunks = self._safe_vector_query(
            user_id,
            norm_query.original_query,
            top_k=4,
            categories=target_cats,
            period=vector_period,
        )

        period_txs = self.db.get_transactions(
            user_id, primary_scope.start_date, primary_scope.end_date, categories=target_cats
        )
        if is_income_query:
            income_txs = [t for t in period_txs if t.is_income]
            evidence = list((income_txs or period_txs)[:10])
        else:
            evidence = list(period_txs[:10])

        context_lines = [
            "### SỐ LIỆU ĐỐI CHIẾU XÁC THỰC (VERIFIED METRICS):",
            f"- Thời gian: {primary_scope.label}",
            f"- Tổng chi tiêu: {format_currency_vn(metrics['total_expense'])}",
            f"- Số lượng giao dịch: {metrics['transaction_count']}",
            f"- Chi tiêu trung bình: {format_currency_vn(metrics['average_expense'])}",
            f"- Khoản chi lớn nhất: {format_currency_vn(metrics['max_expense'])}",
            f"- Tổng thu nhập: {format_currency_vn(metrics['total_income'])}",
            f"- Số dư tiết kiệm: {format_currency_vn(metrics['net_savings'])} ({metrics['savings_rate_pct']:.2f}%)",
        ]
        if (not target_cats or len(target_cats) > 1) and metrics.get("category_breakdown"):
            context_lines.append("- Cơ cấu chi tiêu danh mục:")
            for cname, ctotal in metrics["category_breakdown"].items():
                context_lines.append(f"  + {cname}: {format_currency_vn(ctotal)}")

        if not period_txs:
            all_user_txs = self.db.get_transactions(user_id)
            if all_user_txs:
                avail_months = sorted({t.date.strftime("%Y-%m") for t in all_user_txs})
                context_lines.append(
                    f"- Ghi chú: Không có giao dịch trong kỳ được hỏi. Các tháng hiện có dữ liệu: {', '.join(avail_months)}."
                )

        if self.budget_caps_provider is not None:
            try:
                caps = self.budget_caps_provider(user_id) or {}
            except Exception as exc:
                logger.warning("Failed to fetch budget caps for user '%s': %s", user_id, exc)
                caps = {}

            if caps:
                breakdown = dict(metrics.get("category_breakdown") or {})
                if target_cats and len(target_cats) == 1 and target_cats[0] not in breakdown:
                    breakdown[target_cats[0]] = float(metrics.get("total_expense", 0.0))

                caps_summary: Dict[str, Dict[str, float]] = {}
                context_lines.append("\n### HẠN MỨC NGÂN SÁCH (BUDGET CAPS):")
                for cap_cat, raw_limit in caps.items():
                    cap_limit = float(raw_limit)
                    spent_val = float(breakdown.get(cap_cat, 0.0))
                    remaining = round(cap_limit - spent_val, 2)
                    util_pct = round((spent_val / cap_limit * 100), 2) if cap_limit > 0 else 0.0
                    caps_summary[cap_cat] = {
                        "limit": cap_limit,
                        "spent": spent_val,
                        "remaining": remaining,
                        "utilization_pct": util_pct,
                    }
                    status_lbl = (
                        "Vượt hạn mức"
                        if cap_limit > 0 and spent_val > cap_limit
                        else ("Cảnh báo >=80%" if cap_limit > 0 and util_pct >= 80.0 else "Trong hạn mức")
                    )
                    context_lines.append(
                        f"- {cap_cat}: Hạn mức {format_currency_vn(cap_limit)} | "
                        f"Đã chi {format_currency_vn(spent_val)} ({util_pct:.1f}%) | "
                        f"Còn lại {format_currency_vn(remaining)} [{status_lbl}]"
                    )
                metrics["budget_caps"] = caps_summary

        context_lines.extend(["", "### CÁC TÓM TẮT TRÍCH XUẤT TỪ VECTOR STORE:"])
        for c in chunks:
            context_lines.append(f"- {c.text_content}")

        if norm_query.intent == "anomaly_check":
            anomalies = self.anomaly_detector.detect_anomalies(period_txs)
            if anomalies:
                seen_ids = {t.id for t in evidence}
                context_lines.append("\n### CẢNH BÁO CHI TIÊU BẤT THƯỜNG (STATISTICAL ANOMALIES):")
                anomaly_facts: List[Dict[str, Any]] = []
                for a in anomalies[:3]:
                    context_lines.append(f"- {a.message}")
                    anomaly_facts.append(
                        {
                            "transaction_id": a.transaction.id,
                            "amount": a.transaction.amount,
                            "category_mean": a.category_mean,
                            "z_score": a.z_score,
                        }
                    )
                    if a.transaction.id not in seen_ids:
                        evidence.insert(0, a.transaction)
                        seen_ids.add(a.transaction.id)
                metrics["anomalies"] = anomaly_facts

        return "\n".join(context_lines), metrics, evidence

    @staticmethod
    def _build_deterministic_fallback_answer(
        norm_query: NormalizedQuery,
        metrics: Dict[str, Any],
        evidence: List[Transaction],
    ) -> str:
        """
        ADR 0010 Step 4: Emits a verified deterministic statistical summary with a raw
        transaction list whenever the LLM fails the verification gate after retries.
        """
        lines = ["Số liệu đối chiếu trực tiếp từ hệ thống (đã xác thực 100% từ cơ sở dữ liệu):"]

        if "periods_summary" in metrics:
            for item in metrics["periods_summary"]:
                lines.append(
                    f"- {item['label']}: Tổng chi tiêu {format_currency_vn(item['total_expense'])} "
                    f"({item['transaction_count']} giao dịch)"
                )
            lines.append(
                f"- Chênh lệch: {format_currency_vn(metrics['difference_amount'])} "
                f"({metrics.get('percentage_change', 0.0):+.2f}%)"
            )
        else:
            scope_label = norm_query.temporal_scopes[0].label if norm_query.temporal_scopes else ""
            lines.append(f"- Thời gian: {scope_label}")
            lines.append(
                f"- Tổng chi tiêu: {format_currency_vn(metrics.get('total_expense', 0.0))} "
                f"({metrics.get('transaction_count', 0)} giao dịch)"
            )
            if metrics.get("total_income", 0.0) > 0:
                lines.append(
                    f"- Tổng thu nhập: {format_currency_vn(metrics['total_income'])} | "
                    f"Tiết kiệm: {format_currency_vn(metrics.get('net_savings', 0.0))} "
                    f"({metrics.get('savings_rate_pct', 0.0):.2f}%)"
                )

        if evidence:
            lines.append("\nCác giao dịch dẫn chứng tiêu biểu:")
            for tx in evidence[:5]:
                lines.append(
                    f"- [{tx.date.strftime('%d/%m/%Y')}] {tx.category}: "
                    f"{tx.description or tx.category} — {format_currency_vn(tx.amount)}"
                )

        return "\n".join(lines)

    def ask(
        self,
        user_id: str,
        question: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> BudgetResponse:
        """
        Executes the full RAG pipeline:
        Query Normalization -> Dual-Path Retrieval -> LLM Generation -> Verification Gate.
        """
        norm_query = self.normalizer.normalize(question)

        def _retrieve_context() -> Tuple[str, Dict[str, Any], List[Transaction]]:
            if norm_query.is_comparative and len(norm_query.temporal_scopes) >= 2:
                return self._build_comparative_context(user_id, norm_query)
            return self._build_standard_context(user_id, norm_query)

        try:
            context_str, metrics, evidence = _retrieve_context()
        except VectorDimensionMismatchError:
            logger.warning(
                "Auto-reindexing user '%s' after ChromaDB embedding dimension switch.",
                user_id,
            )
            self.reindex_user(user_id)
            context_str, metrics, evidence = _retrieve_context()

        system_prompt = (
            "Bạn là BudgetBot - trợ lý tài chính cá nhân thông minh và trung thực. "
            "Nhiệm vụ của bạn là trả lời các câu hỏi về chi tiêu của người dùng một cách ngắn gọn, rõ ràng. "
            "Trả lời cùng ngôn ngữ với câu hỏi của người dùng (tiếng Việt nếu hỏi tiếng Việt, tiếng Anh nếu hỏi tiếng Anh). "
            "QUY TẮC CỐT LÕI:\n"
            "1. Dựa HOÀN TOÀN vào phần 'SỐ LIỆU ĐỐI CHIẾU XÁC THỰC' và context được cung cấp.\n"
            "2. Tuyệt đối KHÔNG tự ý bịa đặt, phỏng đoán hoặc làm tròn sai lệch bất kỳ con số nào.\n"
            "3. Nếu context không có thông tin, hãy thông báo rõ ràng là chưa ghi nhận giao dịch.\n"
            "4. Đưa ra lời khuyên ngắn gọn, thực tế nếu người dùng hỏi về tối ưu ngân sách."
        )

        history_block = ""
        if history:
            recent = history[-6:]
            formatted_turns = [
                f"- {turn.get('role', 'user')}: {turn.get('content', '')}"
                for turn in recent
                if turn.get("content")
            ]
            if formatted_turns:
                history_block = "LỊCH SỬ HỘI THOẠI GẦN ĐÂY:\n" + "\n".join(formatted_turns) + "\n\n"

        user_prompt = (
            f"{history_block}"
            f"CÂU HỎI CỦA NGƯỜI DÙNG: {question}\n\n"
            f"THÔNG TIN VÀ SỐ LIỆU XÁC THỰC:\n{context_str}\n\n"
            "Hãy trả lời câu hỏi:"
        )

        draft_answer = ""
        verification_passed = False
        faithfulness = 1.0
        discrepancies: List[str] = []
        status = "passed"
        attempt = 0
        rejected_draft: Optional[str] = None

        for attempt in range(2):
            try:
                draft_answer = self.llm.generate(user_prompt, system_prompt)
            except ProviderError as exc:
                if attempt == 0:
                    raise
                logger.warning(
                    "LLM retry attempt %d failed (%s); falling back to deterministic verified summary.",
                    attempt + 1,
                    exc,
                )
                verification_passed = False
                break

            if not draft_answer or not draft_answer.strip():
                verification_passed = False
                faithfulness = 0.0
                discrepancies = ["Mô hình không trả về nội dung văn bản."]
                user_prompt += (
                    "\n\n[CẢNH BÁO TỪ HỆ THỐNG]: Câu trả lời vừa rồi bị trống. "
                    "Hãy viết câu trả lời trực tiếp, ngắn gọn bằng văn bản dựa trên SỐ LIỆU ĐỐI CHIẾU XÁC THỰC."
                )
                continue

            verification_passed, faithfulness, discrepancies = FaithfulnessVerifier.verify(
                draft_answer, metrics, evidence
            )

            if verification_passed:
                status = "passed" if attempt == 0 else "corrected"
                break

            user_prompt += (
                f"\n\n[CẢNH BÁO TỪ HỆ THỐNG XÁC THỰC]: Câu trả lời của bạn chứa các con số chưa được xác thực: {discrepancies}. "
                "Hãy viết lại câu trả lời và CHỈ sử dụng chính xác các con số trong phần SỐ LIỆU ĐỐI CHIẾU XÁC THỰC."
            )

        if not verification_passed or not draft_answer.strip():
            # ADR 0010 Step 4: Replace hallucinated or empty draft with verified deterministic summary
            status = "failed"
            rejected_draft = draft_answer.strip()
            draft_answer = self._build_deterministic_fallback_answer(norm_query, metrics, evidence)

        trace: Dict[str, Any] = {
            "query_intent": norm_query.intent,
            "is_comparative": norm_query.is_comparative,
            "temporal_scopes": [s.model_dump(mode="json") for s in norm_query.temporal_scopes],
            "target_categories": norm_query.target_categories,
            "discrepancies_detected": discrepancies,
            "verification_attempts": attempt + 1,
            "mock_llm": self.is_using_mock_llm,
            "llm_framework": (
                "langchain"
                if isinstance(self.llm, LangChainLLMProvider)
                else ("mock" if self.is_using_mock_llm else type(self.llm).__name__)
            ),
        }
        if rejected_draft is not None:
            trace["rejected_draft"] = rejected_draft

        return BudgetResponse(
            answer=draft_answer.strip(),
            evidence_transactions=evidence,
            metrics=metrics,
            verification_status=status,  # type: ignore
            faithfulness_score=faithfulness,
            execution_trace=trace,
        )
