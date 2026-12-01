# Multi-User Vector Isolation

## Context
Under personal data protection regulations (such as Vietnam Decree 13/2023/ND-CP) and fundamental privacy principles, personal financial records are sensitive. In multi-user deployments, vector databases can suffer from data leakage if user isolation is solely left to optional, caller-provided query filters.

## Decision
We enforce mandatory, non-bypassable `user_id` scoping at the vector adapter layer. Every vector write, read, search, and delete operation requires a verified `user_id` parameter, which automatically injects hard metadata partition constraints (`where={"user_id": user_id}`) into ChromaDB operations.

## Trade-offs & Consequences
- **Advantages**: Eliminates cross-account data leakage by design; complies with personal data privacy mandates.
- **Costs**: All queries and indexing tasks must carry a validated tenant context.
