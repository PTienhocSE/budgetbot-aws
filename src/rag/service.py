"""BudgetBot RAG Service orchestrating pfm_rag inside the BudgetBot FastAPI backend."""

from __future__ import annotations

from collections import defaultdict
import json
import logging
import os
import re
import threading
from typing import Any, Dict, List, Literal, Optional, Set, Tuple

from pydantic import BaseModel, Field, field_validator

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
from pfm_rag.adapters.vector import ChromaVectorAdapter
from pfm_rag.aggregator import format_currency_vn
from pfm_rag.engine import BudgetRAGEngine
from pfm_rag.normalizer import VietnameseNormalizer

from src.adapters import caps as caps_store
from src.config import config
from src.rag.db_adapter import BudgetBotDatabaseAdapter, canonicalize_category, parse_txn_date

logger = logging.getLogger(__name__)


class CoachInsightModel(BaseModel):
    title: str
    description: str
    type: Literal["positive", "warning", "neutral"] = "neutral"
    actionable_steps: List[str] = Field(default_factory=list)

    @field_validator("type", mode="before")
    @classmethod
    def _normalize_type(cls, v: Any) -> str:
        val = str(v or "").strip().lower()
        return val if val in ("positive", "warning", "neutral") else "neutral"

    @field_validator("actionable_steps", mode="before")
    @classmethod
    def _normalize_steps(cls, v: Any) -> List[str]:
        if isinstance(v, str):
            return [v] if v.strip() else []
        if isinstance(v, list):
            return [str(item) for item in v if str(item).strip()]
        return []


class SuggestedCapModel(BaseModel):
    category: str
    suggested_cap: float
    reason: str = ""

    @field_validator("category", mode="before")
    @classmethod
    def _normalize_category(cls, v: Any) -> str:
        return canonicalize_category(str(v or ""))

    @field_validator("suggested_cap", mode="before")
    @classmethod
    def _normalize_cap_amount(cls, v: Any) -> float:
        if isinstance(v, str):
            digits = re.sub(r"[^\d.]", "", v.replace(",", ""))
            return float(digits) if digits else 0.0
        return float(v)


class CoachOutputModel(BaseModel):
    insights: List[CoachInsightModel]
    suggested_caps: List[SuggestedCapModel] = Field(default_factory=list)


class BudgetBotRAGService:
    """
    Facade connecting BudgetBot's FastAPI routes, userstore, and budget_caps
    with pfm_rag's Dual-Path RAG engine and incremental ChromaDB index.
    """

    def __init__(
        self,
        userstore: Any,
        engine: Optional[BudgetRAGEngine] = None,
        chroma_dir: Optional[str] = None,
        allow_mock: Optional[bool] = None,
    ):
        self.userstore = userstore
        self.db_adapter = BudgetBotDatabaseAdapter(userstore)
        self._index_lock = threading.RLock()

        resolved_chroma_dir = config.rag_chroma_dir if chroma_dir is None else chroma_dir
        resolved_allow_mock = config.rag_allow_mock if allow_mock is None else allow_mock
        self.chroma_dir = resolved_chroma_dir

        if engine is not None:
            self.engine = engine
            return

        emb_provider = self._build_embedding_provider(resolved_allow_mock)
        llm_provider = self._build_llm_provider(resolved_allow_mock)

        persist_dir = (
            resolved_chroma_dir
            if resolved_chroma_dir and resolved_chroma_dir.strip() != ":memory:"
            else None
        )
        collection_name = (
            "budgetbot_pfm_chunks"
            if persist_dir
            else f"budgetbot_pfm_mem_{id(self)}"
        )
        vector_adapter = ChromaVectorAdapter(
            embedding_provider=emb_provider,
            collection_name=collection_name,
            persist_directory=persist_dir,
        )
        normalizer = VietnameseNormalizer(taxonomy="budgetbot")

        self.engine = BudgetRAGEngine(
            db_adapter=self.db_adapter,
            vector_adapter=vector_adapter,
            llm_provider=llm_provider,
            embedding_provider=emb_provider,
            normalizer=normalizer,
            allow_mock_fallback=resolved_allow_mock,
            budget_caps_provider=self._safe_get_caps,
        )

    @staticmethod
    def _build_embedding_provider(allow_mock: bool) -> EmbeddingProvider:
        emb_backend = (config.rag_embedding_provider or "").strip().lower()
        emb_base_url = (config.rag_embedding_base_url or "").strip()
        emb_api_key = (config.rag_embedding_api_key or os.getenv("OPENAI_API_KEY") or "").strip()
        emb_model = (config.rag_embedding_model or "").strip() or None
        emb_device = (config.rag_embedding_device or "").strip() or None

        if emb_backend == "local":
            return SentenceTransformerEmbeddingProvider(
                model_name=emb_model or SentenceTransformerEmbeddingProvider.DEFAULT_MODEL,
                device=emb_device,
            )
        if emb_base_url or emb_api_key:
            return OpenAIEmbeddingProvider(
                api_key=emb_api_key or None,
                model=emb_model,
                base_url=emb_base_url or None,
            )
        if allow_mock:
            return MockEmbeddingProvider()
        raise ValueError(
            "Embedding backend not configured. Set PFM_RAG_EMBEDDING_BASE_URL, OPENAI_API_KEY, "
            "or PFM_RAG_EMBEDDING_PROVIDER=local."
        )

    @staticmethod
    def _build_llm_provider(allow_mock: bool) -> LLMProvider:
        provider_cfg = (config.rag_llm_provider or "").strip().lower()
        llm_base_url = (config.rag_llm_base_url or "").strip()
        llm_api_key = (config.rag_llm_api_key or os.getenv("OPENAI_API_KEY") or "").strip()
        llm_model = (config.rag_llm_model or "").strip() or None
        gemini_key = (config.gemini_api_key or "").strip()
        ollama_url = (config.ollama_base_url or "").strip()

        if provider_cfg == "openai_raw" and (llm_base_url or llm_api_key):
            return OpenAILLMProvider(
                api_key=llm_api_key or None,
                model=llm_model,
                base_url=llm_base_url or None,
            )
        if provider_cfg in ("gemini", "google") or (
            not provider_cfg and not llm_base_url and not llm_api_key and gemini_key
        ):
            return LangChainLLMProvider.from_config(
                provider="gemini",
                api_key=llm_api_key or gemini_key or None,
                model=llm_model,
            )
        if provider_cfg == "ollama" or (
            not provider_cfg and not llm_base_url and not llm_api_key and ollama_url
        ):
            return LangChainLLMProvider.from_config(
                provider="ollama",
                model=llm_model,
                base_url=llm_base_url or ollama_url or None,
            )
        if llm_base_url or llm_api_key:
            return LangChainLLMProvider.from_config(
                provider=provider_cfg or "langchain",
                api_key=llm_api_key or None,
                model=llm_model,
                base_url=llm_base_url or None,
            )
        if allow_mock:
            return MockLLMProvider()
        raise ValueError(
            "LLM backend not configured. Set PFM_RAG_LLM_BASE_URL, OPENAI_API_KEY, "
            "GEMINI_API_KEY, or PFM_RAG_LLM_PROVIDER."
        )

    @staticmethod
    def _safe_get_caps(user_id: str) -> Dict[str, float]:
        try:
            return caps_store.get_caps(user_id) or {}
        except Exception as exc:
            logger.debug("Could not load budget caps for user '%s': %s", user_id, exc)
            return {}

    @staticmethod
    def _extract_period_and_category(txn: Optional[Dict[str, Any]]) -> Optional[Tuple[str, Optional[str]]]:
        if not txn:
            return None
        dt = parse_txn_date(txn.get("date") or txn.get("txn_date"))
        period = dt.strftime("%Y-%m")
        raw_amount = float(txn.get("amount", 0.0))
        cat = canonicalize_category(txn.get("category"))
        is_income = (cat == "Income") or (raw_amount > 0)
        return period, (None if is_income else cat)

    def ensure_user_indexed(self, user_id: str) -> None:
        """Lazily backfills ChromaDB chunks for users with existing DB rows."""
        with self._index_lock:
            if not self.engine.vector_store.has_user_chunks(user_id):
                txs = self.db_adapter.get_transactions(user_id)
                if txs:
                    try:
                        self.engine.reindex_user(user_id)
                    except (ProviderError, TimeoutError) as exc:
                        logger.warning(
                            "Non-fatal lazy RAG backfill skipped for user '%s': %s",
                            user_id,
                            exc,
                        )

    def sync_after_create(self, user_id: str, txn: Optional[Dict[str, Any]]) -> None:
        info = self._extract_period_and_category(txn)
        if not info:
            return
        period, exp_cat = info
        touched: Set[str] = {exp_cat} if exp_cat else set()
        self._safe_sync_periods(user_id, {period: touched})

    def sync_after_batch(self, user_id: str, txns: List[Dict[str, Any]]) -> None:
        if not txns:
            return
        touched_by_period: Dict[str, Set[str]] = defaultdict(set)
        for txn in txns:
            info = self._extract_period_and_category(txn)
            if not info:
                continue
            period, exp_cat = info
            touched_by_period.setdefault(period, set())
            if exp_cat:
                touched_by_period[period].add(exp_cat)
        if touched_by_period:
            self._safe_sync_periods(user_id, touched_by_period)

    def sync_after_update(
        self,
        user_id: str,
        before_txn: Optional[Dict[str, Any]],
        after_txn: Optional[Dict[str, Any]],
    ) -> None:
        touched_by_period: Dict[str, Set[str]] = defaultdict(set)
        for item in (before_txn, after_txn):
            info = self._extract_period_and_category(item)
            if not info:
                continue
            period, exp_cat = info
            touched_by_period.setdefault(period, set())
            if exp_cat:
                touched_by_period[period].add(exp_cat)
        if touched_by_period:
            self._safe_sync_periods(user_id, touched_by_period)

    def sync_after_delete(self, user_id: str, before_txn: Optional[Dict[str, Any]]) -> None:
        info = self._extract_period_and_category(before_txn)
        if not info:
            return
        period, exp_cat = info
        touched: Set[str] = {exp_cat} if exp_cat else set()
        self._safe_sync_periods(user_id, {period: touched})

    def _safe_sync_periods(self, user_id: str, touched_by_period: Dict[str, Set[str]]) -> None:
        try:
            with self._index_lock:
                if not self.engine.vector_store.has_user_chunks(user_id):
                    # First-time index: capture any pre-existing seeded rows alongside new mutations
                    self.engine.reindex_user(user_id)
                    return
                for period in sorted(touched_by_period.keys()):
                    self.engine.reindex_period(
                        user_id,
                        period,
                        touched_categories=touched_by_period[period],
                    )
        except Exception as exc:
            logger.warning("Non-fatal RAG incremental sync failure for user '%s': %s", user_id, exc)

    def reindex_user(self, user_id: str) -> int:
        with self._index_lock:
            return self.engine.reindex_user(user_id)

    def chat(
        self,
        user_id: str,
        message: str,
        history: Optional[List[Dict[str, str]]] = None,
    ) -> Dict[str, Any]:
        self.ensure_user_indexed(user_id)
        resp = self.engine.ask(user_id, message, history=history)

        serialized_evidence = [
            {
                "id": t.id,
                "date": t.date.strftime("%Y-%m-%d"),
                "description": t.description,
                "amount": t.amount if t.is_income else -t.amount,
                "category": t.category,
                "is_income": t.is_income,
                "confidence": t.metadata.get("confidence", "high"),
            }
            for t in resp.evidence_transactions
        ]

        return {
            "reply": resp.answer,
            "evidence_transactions": serialized_evidence,
            "metrics": resp.metrics,
            "verification_status": resp.verification_status,
            "faithfulness_score": resp.faithfulness_score,
            "execution_trace": resp.execution_trace,
        }

    def get_anomalies(self, user_id: str, period: Optional[str] = None) -> List[Dict[str, Any]]:
        reports = self.engine.detect_anomalies(user_id, period=period)
        return [
            {
                "transaction_id": r.transaction.id,
                "date": r.transaction.date.strftime("%Y-%m-%d"),
                "description": r.transaction.description,
                "category": r.transaction.category,
                "amount": r.transaction.amount if r.transaction.is_income else -r.transaction.amount,
                "category_mean": r.category_mean,
                "category_std": r.category_std,
                "z_score": r.z_score,
                "message": r.message,
            }
            for r in reports
        ]

    def generate_coach_insights(
        self,
        user_id: str,
        curr_totals: Dict[str, float],
        prev_totals: Dict[str, float],
        current_month_str: str,
        prev_month_str: str,
    ) -> Dict[str, Any]:
        anomalies = self.get_anomalies(user_id, period=current_month_str)
        active_caps = self._safe_get_caps(user_id)

        if not self.engine.is_using_mock_llm:
            anomaly_lines = [a["message"] for a in anomalies[:3]]
            prompt = (
                "Analyze the user's financial data and return personalized insights and budget cap suggestions.\n"
                f"Previous Month ({prev_month_str}) Expenses (VND): {json.dumps(prev_totals, ensure_ascii=False)}\n"
                f"Current Month ({current_month_str}) Expenses (VND): {json.dumps(curr_totals, ensure_ascii=False)}\n"
                f"Active Budget Caps (VND): {json.dumps(active_caps, ensure_ascii=False)}\n"
                f"Statistical Anomalies: {json.dumps(anomaly_lines, ensure_ascii=False)}\n\n"
                "Respond STRICTLY with raw JSON (no markdown code fences, no prose). Schema:\n"
                "{\n"
                '  "insights": [\n'
                '    {"title": "...", "description": "...", "type": "positive|warning|neutral", "actionable_steps": ["..."]}\n'
                "  ],\n"
                '  "suggested_caps": [\n'
                '    {"category": "Food|Transport|...", "suggested_cap": 2000000, "reason": "..."}\n'
                "  ]\n"
                "}"
            )
            system_prompt = (
                "You are BudgetBot Financial Coach. Output ONLY valid JSON matching the exact schema. "
                "Use Vietnamese for user-facing strings while keeping category keys in PascalCase."
            )
            try:
                if isinstance(self.engine.llm, LangChainLLMProvider):
                    parsed = self.engine.llm.generate_json(
                        prompt,
                        system_prompt,
                        schema=CoachOutputModel,
                    )
                else:
                    raw_reply = self.engine.llm.generate(prompt, system_prompt)
                    parsed = self._parse_coach_json(raw_reply)
                if parsed is not None:
                    return {
                        "insights": parsed["insights"],
                        "suggested_caps": parsed["suggested_caps"],
                        "anomalies": anomalies,
                    }
            except Exception as exc:
                logger.warning("Live coach LLM generation failed, falling back to deterministic insights: %s", exc)

        return self._build_deterministic_coach(
            curr_totals=curr_totals,
            prev_totals=prev_totals,
            current_month_str=current_month_str,
            prev_month_str=prev_month_str,
            anomalies=anomalies,
            active_caps=active_caps,
        )

    @staticmethod
    def _parse_coach_json(raw_reply: str) -> Optional[Dict[str, Any]]:
        text = (raw_reply or "").strip()
        if "```" in text:
            text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.MULTILINE).strip()
        start_idx = text.find("{")
        end_idx = text.rfind("}")
        if start_idx == -1 or end_idx == -1 or end_idx <= start_idx:
            return None
        try:
            obj = json.loads(text[start_idx : end_idx + 1])
        except json.JSONDecodeError:
            return None
        insights = obj.get("insights")
        suggested_caps = obj.get("suggested_caps")
        if not isinstance(insights, list):
            return None
        if not isinstance(suggested_caps, list):
            suggested_caps = []
        return {"insights": insights, "suggested_caps": suggested_caps}

    @staticmethod
    def _build_deterministic_coach(
        curr_totals: Dict[str, float],
        prev_totals: Dict[str, float],
        current_month_str: str,
        prev_month_str: str,
        anomalies: List[Dict[str, Any]],
        active_caps: Dict[str, float],
    ) -> Dict[str, Any]:
        insights: List[Dict[str, Any]] = []
        suggested_caps: List[Dict[str, Any]] = []

        curr_sum = sum(curr_totals.values())
        prev_sum = sum(prev_totals.values())

        if curr_totals:
            top_cat, top_val = max(curr_totals.items(), key=lambda x: x[1])
            insights.append(
                {
                    "title": f"Danh mục chi lớn nhất: {top_cat}",
                    "description": (
                        f"Trong tháng {current_month_str}, bạn chi nhiều nhất cho {top_cat} "
                        f"({format_currency_vn(top_val)} trên tổng chi {format_currency_vn(curr_sum)})."
                    ),
                    "type": "neutral",
                    "actionable_steps": [
                        f"Rà soát các giao dịch thuộc nhóm {top_cat} để tối ưu khoản chi lớn."
                    ],
                }
            )
        else:
            insights.append(
                {
                    "title": "Chưa có dữ liệu chi tiêu tháng này",
                    "description": f"Chưa ghi nhận khoản chi nào trong tháng {current_month_str}.",
                    "type": "positive",
                    "actionable_steps": ["Tải lên sao kê hoặc ghi chép giao dịch để AI phân tích."],
                }
            )

        if prev_sum > 0 and curr_sum > 0:
            diff = curr_sum - prev_sum
            pct = (diff / prev_sum) * 100.0
            if diff > 0:
                insights.append(
                    {
                        "title": "Chi tiêu tăng so với tháng trước",
                        "description": (
                            f"Tổng chi tháng {current_month_str} tăng {format_currency_vn(diff)} "
                            f"(+{pct:.1f}%) so với tháng {prev_month_str}."
                        ),
                        "type": "warning",
                        "actionable_steps": ["Thiết lập hạn mức chi tiêu cho nhóm tăng mạnh."],
                    }
                )
            else:
                insights.append(
                    {
                        "title": "Kiểm soát chi tiêu hiệu quả",
                        "description": (
                            f"Bạn đã giảm {format_currency_vn(abs(diff))} ({pct:.1f}%) "
                            f"so với tháng {prev_month_str}."
                        ),
                        "type": "positive",
                        "actionable_steps": ["Duy trì kỷ luật chi tiêu hiện tại."],
                    }
                )

        if anomalies:
            top_anom = anomalies[0]
            insights.append(
                {
                    "title": "Phát hiện khoản chi bất thường",
                    "description": top_anom["message"],
                    "type": "warning",
                    "actionable_steps": ["Kiểm tra lại xem đây là chi tiêu phát sinh một lần hay định kỳ."],
                }
            )

        for cat, amt in sorted(curr_totals.items(), key=lambda x: x[1], reverse=True):
            if cat in active_caps and amt > active_caps[cat]:
                insights.append(
                    {
                        "title": f"Vượt hạn mức {cat}",
                        "description": (
                            f"Bạn đã chi {format_currency_vn(amt)}, vượt hạn mức "
                            f"{format_currency_vn(active_caps[cat])} đã đặt."
                        ),
                        "type": "warning",
                        "actionable_steps": [f"Tạm dừng chi tiêu không thiết yếu cho {cat} trong phần còn lại của tháng."],
                    }
                )
            elif cat not in active_caps and amt > 0 and len(suggested_caps) < 3:
                rec_cap = int(round(amt * 0.9 / 50000.0) * 50000) or int(amt)
                suggested_caps.append(
                    {
                        "category": cat,
                        "suggested_cap": rec_cap,
                        "reason": f"Chi tiêu hiện tại là {format_currency_vn(amt)}; đặt hạn mức {format_currency_vn(rec_cap)} giúp tiết kiệm 10%.",
                    }
                )

        return {
            "insights": insights[:5],
            "suggested_caps": suggested_caps,
            "anomalies": anomalies,
        }

    def health_info(self) -> Dict[str, Any]:
        if isinstance(self.engine.embedding_provider, SentenceTransformerEmbeddingProvider):
            emb_mode = "local"
        elif self.engine.is_using_mock_embeddings:
            emb_mode = "mock"
        else:
            emb_mode = "live"

        if isinstance(self.engine.llm, LangChainLLMProvider):
            llm_framework = "langchain"
            llm_provider = getattr(self.engine.llm, "provider_name", "langchain")
        elif self.engine.is_using_mock_llm:
            llm_framework = "mock"
            llm_provider = "mock"
        else:
            llm_framework = "openai_sdk"
            llm_provider = "openai_compatible" if getattr(self.engine.llm, "base_url", None) else "openai"

        return {
            "enabled": True,
            "llm_mode": "mock" if self.engine.is_using_mock_llm else "live",
            "llm_framework": llm_framework,
            "llm_provider": llm_provider,
            "embedding_mode": emb_mode,
            "chroma_dir": self.chroma_dir,
        }
