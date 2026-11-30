# Comparative Multi-Period Analysis Flow

## Context
A primary capability of BudgetBot is evaluating spending dynamics across time (e.g., comparing September expenses to August, or analyzing quarter-over-quarter trends). Relying on a single retrieval pass or expecting the LLM to perform arithmetic across multiple textual summaries leads to calculation errors and missed context.

## Decision
We implement a dedicated Comparative Analysis Flow within the orchestrator:
1. When multiple timeframes are detected in the user query, the engine splits the query into discrete period windows.
2. The engine computes verified comparative metrics (period sums, absolute differences, percentage changes) via the deterministic database engine.
3. Relevant monthly overview chunks for all requested periods are retrieved from ChromaDB.
4. The LLM receives the verified comparative metrics and narrative summaries to synthesize a clear Vietnamese comparative explanation.

## Trade-offs & Consequences
- **Advantages**: Guarantees accurate period-over-period delta calculations; eliminates subtraction errors and percentage hallucinations.
- **Costs**: Incurs multiple database aggregation queries per comparative question.
