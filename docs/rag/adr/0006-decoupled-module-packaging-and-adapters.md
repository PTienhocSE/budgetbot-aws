# Decoupled Module Packaging and Storage Adapters

## Context
The thesis requires BudgetBot's RAG system to be a versatile, plug-and-play module embeddable across diverse host environments: Python web backends (FastAPI), non-Python backends (Node.js), mobile client backends (React Native), or automated conversational channels (Telegram/Zalo OA bots). Hardcoding the module to a single web framework or database driver violates modularity.

## Decision
We package the core engine as a standalone, framework-agnostic Python library (`pfm_rag`) with:
1. Abstract base interfaces (`DatabaseAdapter`, `VectorStoreAdapter`, `LLMProvider`) with out-of-the-box implementations for PostgreSQL/SQLite, ChromaDB, and OpenAI/local embeddings.
2. An optional, lightweight FastAPI REST service layer (`pfm_rag.server`) allowing external non-Python host apps to interact with the engine via standard HTTP endpoints.

## Trade-offs & Consequences
- **Advantages**: True plug-and-play portability; can be imported as an in-process library in Python or deployed as an independent containerized microservice for Node.js / mobile backends.
- **Costs**: Initial development requires maintaining clear interface boundaries and configuration schemas.
