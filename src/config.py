"""Env-driven config for BudgetBot."""
import os
from dataclasses import dataclass

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default)


def _env_any(names: tuple[str, ...], default: str = "") -> str:
    for name in names:
        if name in os.environ:
            val = os.getenv(name, "")
            if val != "":
                return val
    for name in names:
        if name in os.environ:
            return os.getenv(name, "")
    return default


@dataclass(frozen=True)
class Config:
    ai_backend: str = _env("AI_BACKEND", "local")
    ai_model_id: str = _env("AI_MODEL_ID", "anthropic.claude-3-5-haiku-20241022-v1:0")
    aws_region: str = _env("AWS_REGION", "ap-southeast-1")

    storage_backend: str = _env("STORAGE_BACKEND", "local")
    storage_bucket: str = _env("STORAGE_BUCKET", "")
    storage_local_dir: str = _env("STORAGE_LOCAL_DIR", "./_data/uploads")

    userstore_backend: str = _env("USERSTORE_BACKEND", "postgres")
    userstore_table: str = _env("USERSTORE_TABLE", "")
    userstore_postgres_url: str = _env(
        "USERSTORE_POSTGRES_URL",
        "postgresql://postgres:postgres@localhost:5432/budgetbot",
    )
    userstore_sqlite_path: str = _env("USERSTORE_SQLITE_PATH", "./_data/transactions.db")

    default_user_id: str = _env("DEFAULT_USER_ID", "test-user-001")
    log_level: str = _env("LOG_LEVEL", "INFO")


    # Frontend serving (opt-out so backend can be pure API for split deploys)
    serve_frontend: bool = _env("SERVE_FRONTEND", "true").lower() == "true"
    cors_origins: str = _env("CORS_ORIGINS", "*")
    jwt_secret: str = _env("JWT_SECRET", "budgetbot-secure-jwt-secret-key-32bytes-auth-token")
    jwt_algorithm: str = _env("JWT_ALGORITHM", "HS256")
    jwt_exp_minutes: int = int(_env("JWT_EXP_MINUTES", "60"))
    users_table: str = _env("USERS_TABLE", "")

    # Extra DB backends (DocumentDB, MySQL)
    userstore_mongo_url: str = _env("USERSTORE_MONGO_URL", "")
    userstore_mongo_db: str = _env("USERSTORE_MONGO_DB", "budgetbot")
    userstore_mongo_tls_ca: str = _env("USERSTORE_MONGO_TLS_CA", "")
    userstore_mysql_url: str = _env("USERSTORE_MYSQL_URL", "")

    # RAG module (pfm_rag + ChromaDB + LangChain + Unsloth Studio / OpenAI / Gemini / Ollama)
    rag_enabled: bool = _env("RAG_ENABLED", "true").strip().lower() in ("1", "true", "yes")
    rag_chroma_dir: str = _env_any(("RAG_CHROMA_DIR", "PFM_RAG_CHROMA_DIR", "RAG_VECTOR_DIR"), "./_data/chromadb")
    rag_allow_mock: bool = _env_any(("RAG_ALLOW_MOCK", "PFM_RAG_ALLOW_MOCK"), "true").strip().lower() not in ("0", "false", "no")
    rag_llm_provider: str = _env_any(("PFM_RAG_LLM_PROVIDER", "RAG_LLM_PROVIDER"), "")
    rag_llm_base_url: str = _env_any(("PFM_RAG_LLM_BASE_URL", "RAG_LLM_BASE_URL", "OPENAI_BASE_URL"), "")
    rag_llm_api_key: str = _env_any(("PFM_RAG_LLM_API_KEY", "RAG_LLM_API_KEY", "OPENAI_API_KEY"), "")
    rag_llm_model: str = _env_any(("PFM_RAG_LLM_MODEL", "RAG_LLM_MODEL"), "")
    gemini_api_key: str = _env_any(("GEMINI_API_KEY", "GOOGLE_API_KEY"), "")
    ollama_base_url: str = _env("OLLAMA_BASE_URL", "")
    rag_embedding_base_url: str = _env_any(("PFM_RAG_EMBEDDING_BASE_URL", "RAG_EMBEDDING_BASE_URL"), "")
    rag_embedding_api_key: str = _env_any(("PFM_RAG_EMBEDDING_API_KEY", "RAG_EMBEDDING_API_KEY", "OPENAI_API_KEY"), "")
    rag_embedding_model: str = _env_any(("PFM_RAG_EMBEDDING_MODEL", "RAG_EMBEDDING_MODEL"), "")
    rag_embedding_provider: str = _env_any(("PFM_RAG_EMBEDDING_PROVIDER", "RAG_EMBEDDING_PROVIDER"), "")
    rag_embedding_device: str = _env_any(("PFM_RAG_EMBEDDING_DEVICE", "RAG_EMBEDDING_DEVICE"), "cpu")

config = Config()
