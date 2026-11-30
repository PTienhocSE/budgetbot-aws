"""Pytest global configuration and fixtures."""
import os
import tempfile
from pathlib import Path

# Setup isolated test environment variables before modules are imported
os.environ["AI_BACKEND"] = "local"
os.environ["STORAGE_BACKEND"] = "local"
os.environ["USERSTORE_BACKEND"] = "sqlite"
os.environ["RAG_ENABLED"] = "true"
os.environ["RAG_CHROMA_DIR"] = ":memory:"
os.environ["RAG_ALLOW_MOCK"] = "true"
os.environ["PFM_RAG_LLM_PROVIDER"] = ""
os.environ["RAG_LLM_PROVIDER"] = ""
os.environ["PFM_RAG_LLM_BASE_URL"] = ""
os.environ["PFM_RAG_LLM_API_KEY"] = ""
os.environ["PFM_RAG_LLM_MODEL"] = ""
os.environ["PFM_RAG_EMBEDDING_BASE_URL"] = ""
os.environ["PFM_RAG_EMBEDDING_API_KEY"] = ""
os.environ["PFM_RAG_EMBEDDING_MODEL"] = ""
os.environ["PFM_RAG_EMBEDDING_PROVIDER"] = ""
os.environ["OPENAI_API_KEY"] = ""
os.environ["OPENAI_BASE_URL"] = ""
os.environ["GEMINI_API_KEY"] = ""
os.environ["GOOGLE_API_KEY"] = ""
os.environ["OLLAMA_BASE_URL"] = ""

_tmp = tempfile.mkdtemp(prefix="budgetbot-pytest-")
os.environ["STORAGE_LOCAL_DIR"] = str(Path(_tmp) / "uploads")
os.environ["USERSTORE_SQLITE_PATH"] = str(Path(_tmp) / "transactions.db")

