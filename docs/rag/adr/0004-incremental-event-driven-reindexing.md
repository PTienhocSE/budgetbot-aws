# Incremental Event-Driven Re-indexing

## Context
In active budgeting applications, users regularly insert, update, and delete transactions. Re-indexing the entire database across all past months on every transaction modification is computationally wasteful, incurs unnecessary embedding API costs, and introduces noticeable latency into the user experience.

## Decision
We implement an event-driven incremental re-indexing pattern. When a transaction is created, updated, or removed, the engine recomputes and re-embeds only the specific Monthly Category Chunk and Monthly Overall Chunk corresponding to the transaction's month and category. All unaffected historical chunks in ChromaDB remain untouched.

## Trade-offs & Consequences
- **Advantages**: Near-instantaneous updates (sub-second embedding latency); minimal API token consumption; scales efficiently as user transaction volume grows over years.
- **Costs**: Requires tracking chunk identifiers by composite keys (`user_id:YYYY-MM:category` and `user_id:YYYY-MM:overview`) in the vector database.
