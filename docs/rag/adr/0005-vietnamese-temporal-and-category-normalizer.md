# Vietnamese Temporal and Category Normalizer

## Context
Vietnamese users express dates and expenses using conversational, relative phrases (e.g., "tháng này", "tháng trước", "tuần rồi", "3 tháng gần nhất") and informal category terms (e.g., "tiền ăn", "cf", "grab", "tiền nhà"). Passing unnormalized relative strings directly into database queries or vector similarity searches leads to temporal leakage (e.g., returning October data for a November query) and category mismatches.

## Decision
We introduce a dedicated Vietnamese Temporal & Semantic Normalizer at the entry of the query pipeline:
1. Normalizes relative date phrases into concrete ISO date boundaries (`start_date`, `end_date`) relative to the current timestamp.
2. Resolves informal colloquial spending terms to canonical system categories (e.g., "tiền trọ" -> "Bills / Housing", "trà sữa" -> "Food & Beverage").
3. Injects these normalized boundaries as hard metadata filters for ChromaDB retrieval and SQL `WHERE` clauses.

## Trade-offs & Consequences
- **Advantages**: Guarantees strict date isolation across calendar months; maps user slang cleanly to database schema.
- **Costs**: Requires maintaining a Vietnamese temporal parser rule set / small LLM extraction prompt.
