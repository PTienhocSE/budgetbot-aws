# High-Level Facade API (BudgetRAGEngine)

## Context
Integrating multi-stage RAG pipelines into web applications or mobile backends often requires dozens of lines of boilerplate code (instantiating vector stores, tokenizers, query routers, and LLM chains). This complexity inhibits plug-and-play adoption across different services.

## Decision
We expose a single, high-level facade class `BudgetRAGEngine` as the primary public entrypoint. It provides three primary methods:
- `sync_transactions(user_id, transactions)`: Ingests transactions and performs incremental re-indexing.
- `ask(user_id, question)`: Executes normalizer, dual-path retrieval, math verification, and returns `BudgetResponse`.
- `detect_anomalies(user_id, period)`: Identifies statistically unusual transactions.
All inputs and outputs are validated via Pydantic models.

## Trade-offs & Consequences
- **Advantages**: Host applications can integrate complete conversational expense intelligence in 3 lines of code; clean encapsulation of internal pipeline complexity.
- **Costs**: Advanced custom workflows must access underlying stage components directly if they wish to bypass the facade.
