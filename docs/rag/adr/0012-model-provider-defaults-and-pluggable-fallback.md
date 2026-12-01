# Model Provider Defaults and Pluggable Local Fallback

## Context
The graduation thesis benchmarks performance using OpenAI cloud models (`gpt-4o-mini`, `text-embedding-3-small`) while also targeting low-cost, offline deployments using open-source Vietnamese models (e.g., `vietnamese-bi-encoder`). Hardcoding the engine to a single provider restricts either development velocity or academic reproducibility.

## Decision
We implement a pluggable provider interface (`LLMProvider` and `EmbeddingProvider`). By default, the engine configures OpenAI clients for high accuracy and rapid evaluation. In parallel, we provide a pre-built local adapter supporting HuggingFace / SentenceTransformers for 100% offline Vietnamese model execution.

## Trade-offs & Consequences
- **Advantages**: Fast cloud execution during development; complete academic independence and zero API cost when running local models.
- **Costs**: Requires maintaining compatibility across different embedding dimensionalities and tokenizer formats.
