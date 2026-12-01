# Transaction-Level Evidence & Citation Payload

## Context
Commercial personal finance applications in Vietnam (such as Money Lover, Mona AI, and MISA) lack verifiable evidence for their insights. When an AI chatbot reports a spending figure or trend, users have no easy way to confirm which specific transactions contributed to that answer, creating user distrust.

## Decision
The module's response schema mandates returning both a natural language answer and a structured Evidence Payload containing the exact transaction records (IDs, dates, amounts, categories, descriptions) retrieved or computed during execution. Host interfaces (React web, React Native mobile) can directly render these transactions as interactive citation cards or verification tables below the chat bubble.

## Trade-offs & Consequences
- **Advantages**: Solves the verification gap identified in the thesis; provides full auditability and builds trust with users.
- **Costs**: Response payload size increases moderately to transmit structured transaction objects alongside the text.
