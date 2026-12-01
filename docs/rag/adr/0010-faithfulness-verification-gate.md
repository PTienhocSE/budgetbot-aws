# Post-Generation Faithfulness Verification Gate

## Context
In personal expense management, presenting false numbers (such as claiming a user spent 5.000.000 VNĐ when they only spent 3.000.000 VNĐ) erodes user trust and violates the core thesis objective of zero numerical hallucinations (Faithfulness $\ge 80\%$).

## Decision
We implement an automated verification gate between response drafting and final emission:
1. Regex and structured parsing extract all monetary figures and category assertions from the LLM's draft answer.
2. The figures are cross-checked against the deterministic database calculation results and retrieved transaction evidence.
3. If an ungrounded or contradictory number is detected, a reflection loop re-prompts the LLM with the specific mismatch (up to 2 retries).
4. If the discrepancy persists, the engine falls back to emitting the verified deterministic statistical summary with the raw transaction table.

## Trade-offs & Consequences
- **Advantages**: Enforces zero-tolerance for fabricated figures; ensures high Faithfulness scores during RAGAS evaluations.
- **Costs**: Increases response latency and token usage when a draft requires re-generation.
