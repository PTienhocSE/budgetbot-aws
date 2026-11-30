# Built-in RAGAS Evaluation Harness

## Context
Academic validation of the thesis requires systematic, reproducible measurement of RAG quality (Context Precision, Context Recall, and Faithfulness) on an independent Ground Truth test set of realistic Vietnamese personal finance queries. Offloading evaluation to ad-hoc external scripts risks inconsistency and complicates replication.

## Decision
We include an integrated evaluation package (`pfm_rag.evaluation`) within the module:
1. Houses a curated benchmark dataset of 25–30 realistic Vietnamese budgeting questions paired with verified ground-truth context and answers.
2. Integrates the open-source RAGAS evaluation framework to programmatically calculate Context Precision, Context Recall, and Faithfulness.
3. Automatically outputs thesis-ready Markdown/LaTeX tables and summary metrics.

## Trade-offs & Consequences
- **Advantages**: Guarantees reproducibility for the thesis; provides continuous regression testing during model and prompt tuning.
- **Costs**: Requires test data maintenance and LLM judge credits during evaluation runs.
