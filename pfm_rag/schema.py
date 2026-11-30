"""
Canonical schemas and data contracts for the Personal Finance RAG (BudgetBot) module.
"""

from __future__ import annotations
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field


class Transaction(BaseModel):
    """
    Canonical representation of a single personal expense transaction.
    """
    id: str = Field(description="Unique transaction identifier")
    user_id: str = Field(description="Unique user/tenant identifier")
    date: datetime = Field(description="Timestamp of the transaction")
    amount: float = Field(ge=0, description="Monetary value in standard currency unit (e.g., VNĐ)")
    category: str = Field(description="Primary expense category (e.g., 'Ăn uống', 'Di chuyển')")
    description: str = Field(default="", description="User note, bank transfer remark, or merchant description")
    wallet_type: str = Field(default="Tiền mặt", description="Account/Wallet used (e.g., 'Tiền mặt', 'Tài khoản VCB', 'MoMo')")
    is_income: bool = Field(default=False, description="True for income, False for expense")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Arbitrary additional metadata")


class AggregatedChunk(BaseModel):
    """
    A structured, pre-aggregated summary representing either category totals or overall monthly metrics.
    """
    id: str = Field(description="Composite unique ID: user_id:period:category or user_id:period:overview")
    user_id: str = Field(description="Owner user ID")
    chunk_type: Literal["category", "overview", "recent_highlight"] = Field(description="Type of aggregation chunk")
    period: str = Field(description="Calendar period identifier, formatted as YYYY-MM")
    category: Optional[str] = Field(default=None, description="Category name if chunk_type is 'category'")
    text_content: str = Field(description="Natural language Vietnamese text embedded with verified figures for vector embedding")
    metrics: Dict[str, Any] = Field(default_factory=dict, description="Exact pre-computed SQL metrics (sum, count, avg, min, max)")
    transaction_ids: List[str] = Field(default_factory=list, description="IDs of transactions underlying this chunk")


class TemporalScope(BaseModel):
    """
    Normalized date boundary representing an explicit accounting timeframe.
    """
    start_date: datetime = Field(description="Inclusive start timestamp")
    end_date: datetime = Field(description="Inclusive end timestamp")
    label: str = Field(description="Human-readable label, e.g., 'Tháng 05/2026'")
    period_key: str = Field(description="Period key, e.g., '2026-05'")


class NormalizedQuery(BaseModel):
    """
    Structured outcome of the Vietnamese query understanding and normalization step.
    """
    original_query: str
    intent: Literal["metric_lookup", "semantic_search", "comparison", "anomaly_check", "general_advice"]
    is_comparative: bool = False
    temporal_scopes: List[TemporalScope] = Field(default_factory=list)
    target_categories: List[str] = Field(default_factory=list)
    search_keywords: List[str] = Field(default_factory=list)


class AnomalyReport(BaseModel):
    """
    Statistical spending outlier detected against category history.
    """
    transaction: Transaction
    category_mean: float
    category_std: float
    z_score: float
    message: str


class BudgetResponse(BaseModel):
    """
    Final output contract delivered to host applications (React, React Native, Bots).
    """
    answer: str = Field(description="Natural language answer in Vietnamese")
    evidence_transactions: List[Transaction] = Field(default_factory=list, description="Verifiable transaction records substantiating the answer")
    metrics: Dict[str, Any] = Field(default_factory=dict, description="Verified deterministic calculations (sums, differences, percentages)")
    verification_status: Literal["passed", "corrected", "failed"] = Field(default="passed")
    faithfulness_score: float = Field(default=1.0, ge=0.0, le=1.0, description="Proportion of verified claims over total claims")
    execution_trace: Dict[str, Any] = Field(default_factory=dict, description="Execution metadata for auditability")
