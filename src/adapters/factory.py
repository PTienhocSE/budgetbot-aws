from src.config import config
from src.adapters import ai, storage, userstore


def make_ai():
    if config.ai_backend in ("nlp_ml", "nlp", "ml"):
        return ai.NLPAI()
    if config.ai_backend == "local":
        return ai.LocalAI()
    raise ValueError(f"Unknown AI_BACKEND: {config.ai_backend!r} (expected nlp_ml|local)")


def make_storage():
    if config.storage_backend == "local":
        return storage.LocalStorage(base_dir=config.storage_local_dir)
    raise ValueError(f"Unknown STORAGE_BACKEND: {config.storage_backend!r}")


def make_userstore():
    backend = config.userstore_backend
    if backend == "postgres":
        return userstore.PostgresUserStore(url=config.userstore_postgres_url)
    if backend == "sqlite":
        return userstore.SQLiteUserStore(db_path=config.userstore_sqlite_path)
    raise ValueError(f"Unknown USERSTORE_BACKEND: {backend!r} (expected postgres|sqlite)")


def make_rag(userstore_instance):
    if not config.rag_enabled:
        return None
    from src.rag.service import BudgetBotRAGService

    return BudgetBotRAGService(userstore_instance)
