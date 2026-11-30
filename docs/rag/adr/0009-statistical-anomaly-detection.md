# Statistical Anomaly Detection for Unusual Expenses

## Context
Personal finance users frequently seek alerts or explanations about unusual spending (e.g., "Are there any abnormal transactions this week?"). LLMs cannot reliably determine whether a specific expense is anomalous without mathematical baselines, leading to arbitrary or hallucinated flags.

## Decision
We embed a deterministic Statistical Anomaly Detector in the analytical layer. Anomaly status is determined using historical category statistics (e.g. transactions exceeding $\mu + 2\sigma$ or the 95th percentile of historical category transactions). Flagged anomalies are directly passed to the prompt as structured objects for contextual explanation by the LLM.

## Trade-offs & Consequences
- **Advantages**: Provides objective, statistically sound anomaly identification personalized to each user's spending habits.
- **Costs**: Requires sufficient historical transaction volume (minimum threshold) to establish reliable statistical baselines.
