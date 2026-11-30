# Structured Aggregated Chunking Strategy

## Context
Standard RAG pipelines (such as the tutorials in `RAG-crash-course/notebooks`) apply character- or token-based text splitters to continuous documents. In personal financial management (PFM), user data is composed of relational transaction records (date, amount, category, description). Embedding raw individual transactions leads to thousands of fragmented vectors, loss of macro-period context, and severe LLM hallucination when computing multi-transaction totals or averages.

## Decision
We implement a Structured Aggregated Chunking strategy:
1. **Monthly Category Chunks**: Pre-aggregate transactions into natural language summaries containing exact SQL-computed metrics (transaction count, total expenditure, average per transaction, min/max values, notable expense items).
2. **Monthly Overall Chunks**: Synthesize high-level monthly summaries covering total income, total expenses, net savings, and category distribution percentages.
Only these synthesized, metric-grounded summaries are indexed into ChromaDB.

## Trade-offs & Consequences
- **Advantages**: Preserves macro-financial context; drastically reduces vector database index size (e.g. 500 transactions condensed into ~15-20 aggregated chunks); eliminates LLM arithmetic hallucinations on period totals.
- **Costs**: Requires an aggregation pre-processing step whenever transactions are loaded or modified.
