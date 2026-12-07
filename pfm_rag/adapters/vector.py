"""
Multi-Tenant ChromaDB Vector Store Adapter for BudgetBot.
Implements ADR 0004 (Incremental Re-indexing) and ADR 0007 (Multi-User Vector Isolation).
"""

from __future__ import annotations

from abc import ABC, abstractmethod
import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

import chromadb
from chromadb.api.models.Collection import Collection

from pfm_rag.adapters.providers import EmbeddingProvider
from pfm_rag.schema import AggregatedChunk

logger = logging.getLogger(__name__)


class VectorDimensionMismatchError(RuntimeError):
    """Raised when the active embedding dimension differs from an existing ChromaDB collection."""


def _is_dimension_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return "dimension" in msg or "dimensionality" in msg


class VectorStoreAdapter(ABC):
    @abstractmethod
    def upsert_chunks(self, user_id: str, chunks: List[AggregatedChunk]) -> None:
        pass

    @abstractmethod
    def query(
        self,
        user_id: str,
        query_text: str,
        top_k: int = 4,
        category: Optional[str] = None,
        period: Optional[str] = None,
        categories: Optional[List[str]] = None,
        query_embedding: Optional[List[float]] = None,
    ) -> List[AggregatedChunk]:
        pass

    @abstractmethod
    def delete_chunk(self, user_id: str, chunk_id: str) -> None:
        pass

    def has_user_chunks(self, user_id: str) -> bool:
        return False


class ChromaVectorAdapter(VectorStoreAdapter):
    """
    ChromaDB vector store adapter enforcing strict non-bypassable user_id scoping.
    """

    def __init__(
        self,
        embedding_provider: EmbeddingProvider,
        collection_name: str = "pfm_aggregated_chunks",
        persist_directory: Optional[str] = None,
    ):
        self.embedding_provider = embedding_provider
        self.collection_name = collection_name
        if persist_directory:
            Path(persist_directory).expanduser().resolve().mkdir(parents=True, exist_ok=True)
            self.client = chromadb.PersistentClient(path=persist_directory)
        else:
            self.client = chromadb.Client()

        self.collection: Collection = self.client.get_or_create_collection(
            name=collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def reset_collection(self) -> None:
        """Drops and recreates the ChromaDB collection (e.g. after switching embedding models)."""
        try:
            self.client.delete_collection(name=self.collection_name)
        except Exception:
            pass
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def upsert_chunks(self, user_id: str, chunks: List[AggregatedChunk]) -> None:
        if not chunks:
            return

        for c in chunks:
            if c.user_id != user_id:
                raise ValueError(
                    f"Chunk '{c.id}' belongs to user '{c.user_id}', expected '{user_id}'."
                )

        texts = [c.text_content for c in chunks]
        embeddings = self.embedding_provider.embed_batch(texts)
        ids = [c.id for c in chunks]

        metadatas = [
            {
                "user_id": user_id,  # Mandatory tenant isolation
                "period": c.period,
                "chunk_type": c.chunk_type,
                "category": c.category or "none",
                "metrics_json": json.dumps(c.metrics, ensure_ascii=False),
                "transaction_ids": json.dumps(c.transaction_ids),
            }
            for c in chunks
        ]

        try:
            self.collection.upsert(
                ids=ids,
                embeddings=embeddings,
                documents=texts,
                metadatas=metadatas,
            )
        except Exception as exc:
            if _is_dimension_error(exc):
                logger.warning(
                    "ChromaDB embedding dimension mismatch during upsert (%s). "
                    "Resetting collection '%s' for the new embedding model.",
                    exc,
                    self.collection_name,
                )
                self.reset_collection()
                self.collection.upsert(
                    ids=ids,
                    embeddings=embeddings,
                    documents=texts,
                    metadatas=metadatas,
                )
            else:
                raise

    def query(
        self,
        user_id: str,
        query_text: str,
        top_k: int = 4,
        category: Optional[str] = None,
        period: Optional[str] = None,
        categories: Optional[List[str]] = None,
        query_embedding: Optional[List[float]] = None,
    ) -> List[AggregatedChunk]:
        if self.collection.count() == 0:
            return []

        if query_embedding is None:
            query_embedding = self.embedding_provider.embed_text(query_text)

        # Enforce non-bypassable user_id tenant partition
        conditions: List[Dict[str, Any]] = [{"user_id": user_id}]

        target_cats: List[str] = []
        if categories:
            for c in categories:
                if c and c not in target_cats:
                    target_cats.append(c)
        if category and category not in target_cats:
            target_cats.append(category)

        if len(target_cats) == 1:
            conditions.append({"category": target_cats[0]})
        elif len(target_cats) > 1:
            conditions.append({"category": {"$in": target_cats}})

        if period:
            conditions.append({"period": period})

        where_filter: Dict[str, Any] = (
            {"$and": conditions} if len(conditions) > 1 else {"user_id": user_id}
        )

        # Cap n_results to existing collection size to avoid Chroma warnings/errors
        effective_top_k = min(top_k, self.collection.count())
        if effective_top_k <= 0:
            return []

        try:
            res = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=effective_top_k,
                where=where_filter,
            )
        except Exception as exc:
            if _is_dimension_error(exc):
                logger.warning(
                    "ChromaDB embedding dimension mismatch during query (%s). "
                    "Resetting collection '%s' so the caller can auto-reindex.",
                    exc,
                    self.collection_name,
                )
                self.reset_collection()
                raise VectorDimensionMismatchError(str(exc)) from exc
            raise

        results: List[AggregatedChunk] = []
        if not res or not res["ids"] or not res["ids"][0]:
            return results

        ids = res["ids"][0]
        docs = res["documents"][0]
        metadatas = res["metadatas"][0]

        for cid, doc, meta in zip(ids, docs, metadatas):
            metrics = json.loads(meta.get("metrics_json", "{}"))
            tx_ids = json.loads(meta.get("transaction_ids", "[]"))
            results.append(
                AggregatedChunk(
                    id=cid,
                    user_id=meta["user_id"],
                    chunk_type=meta["chunk_type"],
                    period=meta["period"],
                    category=meta["category"] if meta["category"] != "none" else None,
                    text_content=doc,
                    metrics=metrics,
                    transaction_ids=tx_ids,
                )
            )

        return results

    def delete_chunk(self, user_id: str, chunk_id: str) -> None:
        self.collection.delete(
            ids=[chunk_id],
            where={"user_id": user_id},
        )

    def has_user_chunks(self, user_id: str) -> bool:
        if self.collection.count() == 0:
            return False
        res = self.collection.get(where={"user_id": user_id}, limit=1, include=[])
        return bool(res and res.get("ids"))
