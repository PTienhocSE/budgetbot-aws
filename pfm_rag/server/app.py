"""
Optional FastAPI Service Layer for BudgetBot PFM RAG.
Implements ADR 0006: Exposes REST API endpoints for Node.js, Next.js, and mobile clients.
"""

from __future__ import annotations

from contextlib import asynccontextmanager
import hmac
import logging
import os
import threading
from typing import AsyncIterator, Dict, List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from pfm_rag.adapters.db import (
    DatabaseAdapter,
    PostgreSQLDatabaseAdapter,
    SQLiteDatabaseAdapter,
)
from pfm_rag.adapters.providers import (
    EmbeddingProvider,
    LangChainLLMProvider,
    MockEmbeddingProvider,
    OpenAIEmbeddingProvider,
    ProviderError,
    SentenceTransformerEmbeddingProvider,
)
from pfm_rag.adapters.vector import ChromaVectorAdapter
from pfm_rag.engine import BudgetRAGEngine
from pfm_rag.ingestion.csv_importer import BankCSVImporter
from pfm_rag.schema import AnomalyReport, BudgetResponse, Transaction

logger = logging.getLogger(__name__)

try:
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass


class SyncRequest(BaseModel):
    user_id: str = Field(min_length=1)
    transactions: List[Transaction]


class SyncResponse(BaseModel):
    synced_count: int
    message: str


class CSVImportRequest(BaseModel):
    user_id: str = Field(min_length=1)
    csv_content: str = Field(min_length=1)
    default_wallet: str = "Tài khoản ngân hàng"


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatRequest(BaseModel):
    user_id: str = Field(min_length=1)
    question: str
    history: Optional[List[ChatMessage]] = None


class CategoryCorrectionRequest(BaseModel):
    user_id: str = Field(min_length=1)
    transaction_id: str = Field(min_length=1)
    new_category: str = Field(min_length=1)
    old_category: Optional[str] = None


def _build_default_engine() -> BudgetRAGEngine:
    pg_dsn = os.getenv("PFM_RAG_POSTGRES_DSN") or os.getenv("DATABASE_URL")
    db_path = os.getenv("PFM_RAG_DB_PATH", "./data/pfm_rag.db")
    chroma_dir = os.getenv("PFM_RAG_CHROMA_DIR", "./data/chroma")
    emb_backend = os.getenv("PFM_RAG_EMBEDDING_PROVIDER", "").strip().lower()
    allow_mock = os.getenv("PFM_RAG_ALLOW_MOCK", "true").strip().lower() not in (
        "0",
        "false",
        "no",
    )

    db_adapter: DatabaseAdapter
    if pg_dsn:
        db_adapter = PostgreSQLDatabaseAdapter(dsn=pg_dsn)
    else:
        db_adapter = SQLiteDatabaseAdapter(db_path=db_path)

    has_openai = bool(os.getenv("OPENAI_API_KEY"))
    emb_base_url = (os.getenv("PFM_RAG_EMBEDDING_BASE_URL") or "").strip()
    emb_device = (os.getenv("PFM_RAG_EMBEDDING_DEVICE") or "").strip() or None
    embedding_provider: EmbeddingProvider
    if emb_backend == "local":
        local_model = (
            (os.getenv("PFM_RAG_EMBEDDING_MODEL") or "").strip()
            or SentenceTransformerEmbeddingProvider.DEFAULT_MODEL
        )
        embedding_provider = SentenceTransformerEmbeddingProvider(
            model_name=local_model,
            device=emb_device,
        )
    elif emb_base_url or has_openai:
        embedding_provider = OpenAIEmbeddingProvider()
    elif allow_mock:
        embedding_provider = MockEmbeddingProvider()
    else:
        raise ValueError(
            "OPENAI_API_KEY, PFM_RAG_EMBEDDING_BASE_URL, or PFM_RAG_EMBEDDING_PROVIDER=local "
            "is required when PFM_RAG_ALLOW_MOCK is disabled."
        )

    vector_adapter = ChromaVectorAdapter(
        embedding_provider=embedding_provider,
        persist_directory=chroma_dir if chroma_dir and chroma_dir != ":memory:" else None,
    )

    return BudgetRAGEngine(
        db_adapter=db_adapter,
        vector_adapter=vector_adapter,
        embedding_provider=embedding_provider,
        allow_mock_fallback=allow_mock,
    )


def _parse_cors_origins(cors_origins: Optional[List[str]] = None) -> List[str]:
    if cors_origins is not None:
        return cors_origins
    raw = os.getenv("PFM_RAG_CORS_ORIGINS", "http://localhost:3000,http://localhost:5173")
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


def create_app(
    engine: Optional[BudgetRAGEngine] = None,
    api_key: Optional[str] = None,
    cors_origins: Optional[List[str]] = None,
) -> FastAPI:
    engine_lock = threading.Lock()
    state: Dict[str, Optional[BudgetRAGEngine]] = {"engine": engine}

    def get_engine() -> BudgetRAGEngine:
        current = state["engine"]
        if current is not None:
            return current
        with engine_lock:
            if state["engine"] is None:
                state["engine"] = _build_default_engine()
            return state["engine"]

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        get_engine()
        yield

    expected_api_key = api_key if api_key is not None else os.getenv("PFM_RAG_API_KEY", "").strip()
    allowed_origins = _parse_cors_origins(cors_origins)
    allow_credentials = "*" not in allowed_origins

    application = FastAPI(
        title="BudgetBot PFM RAG API",
        description="Conversational Personal Expense Intelligence with Verified Evidence Citations",
        version="1.0.0",
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=allow_credentials,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    def verify_api_key(
        x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
        authorization: Optional[str] = Header(default=None),
    ) -> None:
        if not expected_api_key:
            return
        candidate = x_api_key
        if not candidate and authorization and authorization.lower().startswith("bearer "):
            candidate = authorization[7:].strip()
        if not candidate or not hmac.compare_digest(candidate, expected_api_key):
            raise HTTPException(status_code=401, detail="Invalid or missing API key.")

    @application.get("/api/health")
    def health_check() -> Dict[str, object]:
        rag_engine = get_engine()
        if isinstance(rag_engine.embedding_provider, SentenceTransformerEmbeddingProvider):
            emb_mode = "local"
        elif rag_engine.is_using_mock_embeddings:
            emb_mode = "mock"
        else:
            emb_mode = "live"

        db_backend = (
            "postgresql"
            if isinstance(rag_engine.db, PostgreSQLDatabaseAdapter)
            else "sqlite"
        )
        return {
            "status": "ok",
            "service": "BudgetBot PFM RAG",
            "db_backend": db_backend,
            "llm_mode": "mock" if rag_engine.is_using_mock_llm else "live",
            "llm_framework": (
                "langchain"
                if isinstance(rag_engine.llm, LangChainLLMProvider)
                else ("mock" if rag_engine.is_using_mock_llm else "openai_sdk")
            ),
            "llm_provider": getattr(
                rag_engine.llm,
                "provider_name",
                "mock" if rag_engine.is_using_mock_llm else "openai",
            ),
            "embedding_mode": emb_mode,
            "auth_enabled": bool(expected_api_key),
        }

    @application.post(
        "/api/transactions/sync",
        response_model=SyncResponse,
        dependencies=[Depends(verify_api_key)],
    )
    def sync_transactions(payload: SyncRequest) -> SyncResponse:
        rag_engine = get_engine()
        try:
            count = rag_engine.sync_transactions(payload.user_id, payload.transactions)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except ProviderError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        return SyncResponse(
            synced_count=count,
            message=f"Đã đồng bộ và tạo chỉ mục thành công {count} giao dịch vào hệ thống.",
        )

    @application.post(
        "/api/transactions/import-csv",
        response_model=SyncResponse,
        dependencies=[Depends(verify_api_key)],
    )
    def import_csv(payload: CSVImportRequest) -> SyncResponse:
        rag_engine = get_engine()
        transactions = BankCSVImporter.parse_csv(
            payload.csv_content,
            user_id=payload.user_id,
            default_wallet=payload.default_wallet,
        )
        if not transactions:
            raise HTTPException(status_code=400, detail="No valid transactions found in CSV.")
        try:
            count = rag_engine.sync_transactions(payload.user_id, transactions)
        except ProviderError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        return SyncResponse(
            synced_count=count,
            message=f"Đã nhập và tạo chỉ mục thành công {count} giao dịch từ CSV.",
        )

    @application.delete(
        "/api/transactions/{transaction_id}",
        dependencies=[Depends(verify_api_key)],
    )
    def delete_transaction(
        transaction_id: str,
        user_id: str = Query(..., min_length=1),
    ) -> Dict[str, str]:
        rag_engine = get_engine()
        deleted = rag_engine.delete_transaction(user_id=user_id, transaction_id=transaction_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Transaction not found.")
        return {
            "status": "success",
            "message": f"Đã xóa giao dịch {transaction_id} và cập nhật chỉ mục.",
        }

    @application.post(
        "/api/chat",
        response_model=BudgetResponse,
        dependencies=[Depends(verify_api_key)],
    )
    def chat_with_budget(payload: ChatRequest) -> BudgetResponse:
        if not payload.question.strip():
            raise HTTPException(status_code=400, detail="Question cannot be empty.")
        rag_engine = get_engine()
        history = [m.model_dump() for m in payload.history] if payload.history else None
        try:
            return rag_engine.ask(payload.user_id, payload.question, history=history)
        except ProviderError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

    @application.get(
        "/api/anomalies",
        response_model=List[AnomalyReport],
        dependencies=[Depends(verify_api_key)],
    )
    def get_anomalies(
        user_id: str = Query(..., min_length=1),
        period: Optional[str] = None,
    ) -> List[AnomalyReport]:
        rag_engine = get_engine()
        try:
            return rag_engine.detect_anomalies(user_id, period)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @application.post(
        "/api/category-correction",
        dependencies=[Depends(verify_api_key)],
    )
    def correct_category(payload: CategoryCorrectionRequest) -> Dict[str, str]:
        rag_engine = get_engine()
        try:
            updated = rag_engine.handle_category_correction(
                user_id=payload.user_id,
                transaction_id=payload.transaction_id,
                new_category=payload.new_category,
                old_category=payload.old_category,
            )
        except ProviderError as exc:
            raise HTTPException(status_code=502, detail=str(exc)) from exc

        if not updated:
            raise HTTPException(status_code=404, detail="Transaction not found.")

        return {
            "status": "success",
            "message": f"Đã cập nhật danh mục và tái lập chỉ mục thành công cho giao dịch {payload.transaction_id}.",
        }

    return application


app = create_app()
