"""
pfm_rag - Plug-and-Play Personal Finance Retrieval-Augmented Generation (BudgetBot) Module.
"""

from pfm_rag.engine import BudgetRAGEngine
from pfm_rag.schema import (
    Transaction,
    AggregatedChunk,
    BudgetResponse,
    AnomalyReport,
    TemporalScope,
    NormalizedQuery,
)
from pfm_rag.ingestion.csv_importer import BankCSVImporter
from pfm_rag.normalizer import VietnameseNormalizer
from pfm_rag.aggregator import AggregationEngine
from pfm_rag.anomaly import AnomalyDetector
from pfm_rag.verification import FaithfulnessVerifier

__all__ = [
    "BudgetRAGEngine",
    "Transaction",
    "AggregatedChunk",
    "BudgetResponse",
    "AnomalyReport",
    "TemporalScope",
    "NormalizedQuery",
    "BankCSVImporter",
    "VietnameseNormalizer",
    "AggregationEngine",
    "AnomalyDetector",
    "FaithfulnessVerifier",
]
