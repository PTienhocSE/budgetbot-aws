# Canonical Transaction Schema and Bank Statement CSV Ingestion

## Context
Personal financial records originate from diverse platforms: relational databases (PostgreSQL/MySQL), personal bank statement exports (Vietcombank, MB Bank, TPBank), mobile wallet transaction logs, and experimental synthetic datasets. Without a standardized ingestion contract, host applications must write custom translation code for every data source.

## Decision
We define a canonical Pydantic model (`Transaction`) specifying essential fields (`id`, `user_id`, `date`, `amount`, `category`, `description`, `wallet_type`, `is_income`). Additionally, we package a robust CSV Ingestion utility with pre-mapped column definitions for major Vietnamese banking formats to normalize raw statements directly into canonical transactions.

## Trade-offs & Consequences
- **Advantages**: Any host app or raw CSV dataset can be ingested into the RAG engine immediately; guarantees consistent data typing across all downstream calculations and vector chunks.
- **Costs**: Incoming external data must be validated and transformed into the canonical schema before ingestion.
