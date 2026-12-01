# Dual-Path Hybrid Architecture (Deterministic SQL + Semantic RAG)

## Context
Budgeting questions fall along a spectrum: deterministic metric inquiries ("How much did I spend on dining out last month?") versus open-ended semantic inquiries ("Why did my discretionary spending increase recently?" or "Find all transactions related to weekend trips"). Relying solely on vector RAG causes arithmetic mistakes on exact sums, while relying solely on SQL prevents conversational and semantic understanding of unstructured user transaction notes.

## Decision
We implement a Dual-Path hybrid engine:
1. An intent and temporal extractor classifies incoming user prompts as metric-focused, semantic-focused, or hybrid.
2. For metric calculations, deterministic queries execute against the relational transaction store (PostgreSQL/SQL or in-memory Pandas) to produce mathematically verified figures.
3. For qualitative context, semantic search executes against ChromaDB to retrieve relevant transaction notes, anomalous events, and aggregated narratives.
4. The generation LLM merges the verified mathematical results and semantic context into a fluent, grounded Vietnamese response.

## Trade-offs & Consequences
- **Advantages**: 100% calculation accuracy for financial figures; rich conversational nuance for descriptive spending queries.
- **Costs**: Increased orchestration logic in the query routing pipeline.
