# Smart Input Category Correction Hook

## Context
In BudgetBot's dual-pillar design, "Smart Input" handles automated transaction classification while "Smart Insight" provides conversational analytics via RAG. When a user manually corrects a misclassified category (e.g., changing an expense from "Shopping" to "Food & Beverage"), the RAG knowledge base must immediately reflect this correction to prevent answering future queries with stale data.

## Decision
The engine provides an event-driven `handle_category_correction(transaction_id, old_category, new_category)` hook. Invoking this hook triggers targeted incremental re-indexing of both the old and new category chunks for the transaction's month, updating ChromaDB in sub-second time.

## Trade-offs & Consequences
- **Advantages**: Seamless integration between Smart Input and Smart Insight without architectural coupling; eliminates stale financial reporting.
- **Costs**: The host application must trigger the hook upon user category edits.
