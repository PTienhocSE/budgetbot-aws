# BudgetBot (`pfm_rag`) — Complete System Documentation

> **Who this guide is for:** Anyone who wants to understand **how BudgetBot works from the ground up**. Part 1 explains AI, embeddings, and RAG using everyday analogies (no coding or AI background needed). Part 2 walks through what happens step by step when you upload transactions and ask a question. Part 3 is a presentation-style deep dive into all **15 Architectural Decision Records (ADRs)**—explaining the problem, why the conventional approach fails, why we chose our implementation, and what improves. Part 4 serves as a practical technical reference for integrating `pfm_rag` into a real application.

---

## Table of Contents

1. [Part 1 — The Basics (Zero AI/RAG Background Required)](#part-1--the-basics-zero-airag-background-required)
2. [Part 2 — How BudgetBot Works Step by Step](#part-2--how-budgetbot-works-step-by-step)
3. [Part 3 — Deep Dive: All 15 ADRs (Presentation & Comparison)](#part-3--deep-dive-all-15-adrs-presentation--comparison)
4. [Part 4 — Technical & Integration Reference](#part-4--technical--integration-reference)

---

## Part 1 — The Basics (Zero AI/RAG Background Required)

### 1.1 What problem does BudgetBot solve?
Most personal finance apps show static pie charts and transaction lists. When you want a real answer—such as *"How much more did I spend on food this month compared to last month, and why?"*—you usually have to filter dates, export spreadsheets, and do the math yourself.

**BudgetBot (`pfm_rag`)** is a plug-and-play intelligence module that lets users ask natural Vietnamese questions about their personal expenses and get back:
1. A clear, conversational answer in Vietnamese.
2. **100% mathematically verified numbers** (totals, averages, percentage changes).
3. **The supporting transactions** as proof (the most recent matching rows, capped at 10 per answer, plus any flagged anomalies), while the exact count and total of *all* matching rows come straight from SQL—so the user never has to blindly trust the AI.

---

### 1.2 AI & LLMs in 60 Seconds (And Why They Fail at Math)
A **Large Language Model (LLM)**—such as OpenAI's `gpt-4o-mini`—is software trained on billions of pages of text to predict the most plausible next word in a sentence.

* **What LLMs are great at:** Understanding messy human phrasing (*"cf"*, *"tiền trọ"*, *"tháng rồi"*), summarizing patterns, and writing polite, natural replies.
* **What LLMs are terrible at:**
  * **Exact arithmetic over many numbers:** An LLM does not run a calculator internally; it *guesses* numbers based on text patterns. Give it 500 transactions and ask for a sum, and it can easily be off by hundreds of thousands of VND.
  * **Knowing your private data:** Out of the box, an LLM has never seen your bank statement.
  * **Hallucination:** When unsure, an LLM confidently invents plausible-sounding numbers—unacceptable in a finance app.

---

### 1.3 What Are Embeddings & Vector Databases?
Computers normally search text by **exact keywords**: searching for `"food"` will not match `"Bún bò Huế"` or `"Cơm tấm"`.

An **Embedding Model** solves this by converting any sentence into a list of numbers (a **vector**, e.g., 1,536 numbers for OpenAI's `text-embedding-3-small`) representing its *meaning*. Sentences with similar meanings land near each other on a mathematical "map":

* `"Ăn trưa cơm văn phòng"` and `"Nhà hàng Hải sản"` sit close to `"Chi tiêu ăn uống"`.
* `"Đổ xăng Petrolimex"` and `"Grab đi làm"` sit close to `"Di chuyển"`.

A **Vector Database** (BudgetBot uses **ChromaDB**) stores these meaning-vectors so the system can instantly find the summaries most relevant to a user's question—even when the exact words differ.

---

### 1.4 What Is RAG (Retrieval-Augmented Generation)?
Asking an LLM a question by itself is like a **closed-book exam**: it must rely purely on memorized training data.

**RAG (Retrieval-Augmented Generation)** turns it into an **open-book exam**:
1. **Retrieve:** Look up relevant facts from the user's private database first.
2. **Augment:** Paste those retrieved facts into the prompt alongside the user's question.
3. **Generate:** Tell the LLM: *"Answer the user's question using ONLY the facts provided here."*

---

### 1.5 Why Standard RAG Breaks on Personal Finance
Standard RAG tutorials (such as the notebooks in `RAG-crash-course/notebooks/`) are designed for long text documents like company handbooks or PDFs. They chop text into fixed-size slices (e.g., every 500 characters) and retrieve the top 3–5 slices.

Think of that like **putting your bank statements through a paper shredder and only handing the AI 4 random strips of paper**:
* **Broken math:** The AI only sees 4 strips out of hundreds of transactions, so it cannot compute a true monthly total.
* **Temporal leakage:** A query about *"last month"* might accidentally pull a receipt from three months ago just because the words look similar.
* **No audit trail:** If the AI states a number, the user cannot inspect which transactions produced it.

BudgetBot solves this by pairing **traditional SQL database math** (which never hallucinates) with **pre-aggregated semantic summaries** (so the AI always sees the complete financial picture).

---

## Part 2 — How BudgetBot Works Step by Step

BudgetBot has two main workflows: **storing/indexing transactions** when data changes, and **answering questions** when a user chats.

### 2.1 Workflow A: Saving & Indexing Transactions

```mermaid
flowchart LR
    A["Bank CSV or App Data"] -->|"BankCSVImporter / SyncRequest"| B["Canonical Transaction List"]
    B -->|"1. Save raw rows"| C["SQL Database\n(SQLite or PostgreSQL)"]
    B -->|"2. Identify touched months & categories"| D["AggregationEngine"]
    D -->|"3. Build Monthly Overview\n& Category Summaries"| E["Embedding Model\n(OpenAI or Local Vietnamese)"]
    E -->|"4. Upsert vectors scoped by user_id"| F["ChromaDB Vector Store"]
```

1. **Standardize:** Raw bank exports (Vietcombank, Techcombank, MB Bank, etc.) or app payloads are converted into a single clean format (`Transaction` with `id`, `user_id`, `date`, `amount`, `category`, `description`, `wallet_type`, `is_income`, `metadata`).
2. **Store raw records:** All transactions are saved into a relational SQL database (SQLite by default, or PostgreSQL in production), strictly partitioned by `(user_id, id)`.
3. **Pre-aggregate summaries:** Instead of indexing individual receipts, `AggregationEngine` groups transactions by **month** (`YYYY-MM`) and builds:
   * **1 Monthly Overview Chunk:** Total income, total expense, net savings, savings rate %, and category breakdown.
   * **N Monthly Category Chunks:** One summary per active expense category with exact count, sum, average, min, max, and top 3 largest purchases.
4. **Embed & Index incrementally:** Only the affected months and categories are converted to vectors and saved in ChromaDB, tagged with the user's `user_id`.

---

### 2.2 Workflow B: Answering a User's Question

```mermaid
flowchart TD
    Q["User Question:\n'Tháng trước tôi chi ăn uống bao nhiêu?'"] --> N["1. VietnameseNormalizer\n• Dates -> 2026-10-01 .. 2026-10-31\n• Slang 'ăn uống' -> Category 'Ăn uống'\n• Intent -> metric_lookup"]
    N --> SQL["2A. Deterministic SQL Path\nExact SUM, AVG, COUNT, MIN, MAX\n(filtered by user_id + date + category)"]
    N --> VEC["2B. Semantic Vector Path\nChromaDB top-K summaries\n(locked to user_id)"]
    SQL --> CTX["3. Context Assembly\nVerified Metrics + Monthly Summaries + Evidence Rows"]
    VEC --> CTX
    CTX --> LLM["4. LLM Generation\nDrafts Vietnamese explanation"]
    LLM --> GATE{"5. Faithfulness Verification Gate\nDo all numbers in draft match SQL/Evidence?"}
    GATE -->|"Yes"| OUT["6. Return BudgetResponse\n(answer + metrics + evidence_transactions + score)"]
    GATE -->|"1st draft fails (1 reflection retry)"| LLM
    GATE -->|"2nd draft also fails"| FB["Replace draft with 100% deterministic\nSQL summary + transaction list"] --> OUT
```

#### Concrete Walkthrough Example
Suppose the current date is **November 23, 2026**, and the user asks:
> *"Tháng trước tôi đi cf và ăn uống hết bao nhiêu?"* ("How much did I spend on coffee and dining last month?")

1. **Normalize (`VietnameseNormalizer`):**
   * `"tháng trước"` → `2026-10-01 00:00:00` to `2026-10-31 23:59:59.999999` (`period_key="2026-10"`).
   * `"cf"` and `"ăn uống"` → both map to canonical category `["Ăn uống"]`.
   * `"bao nhiêu"` → `intent = "metric_lookup"`.
2. **Dual-Path Retrieval:**
   * **SQL Path** queries the database directly for `user_id`, October 2026, category `"Ăn uống"`, and computes exact values: e.g., `total_expense = 1,230,000`, `transaction_count = 5`, `average_expense = 246,000`.
   * **Vector Path** searches ChromaDB (strictly filtered by `user_id` and `category="Ăn uống"`) for the top-4 most similar summary chunks as narrative context. Because a category filter is present, no period filter is added, so other months' `"Ăn uống"` summaries may also be retrieved. This cannot corrupt the answer's numbers: only SQL `metrics` and `evidence_transactions` count as verified facts in step 4.
   * **Evidence Path** fetches the 10 most recent matching transaction rows from SQL to attach as `evidence_transactions` (the full count—here 5—is always in `metrics["transaction_count"]`).
3. **LLM Synthesis:** The LLM receives the verified numbers and writes a helpful Vietnamese sentence—it never adds or guesses totals itself.
4. **Verification Gate (`FaithfulnessVerifier`):** Before returning the reply, a rule-based auditor extracts every monetary number and percentage from the LLM's draft and checks them against the SQL `metrics` and `evidence_transactions`. If the LLM hallucinated a number (e.g., wrote `1.500.000` instead of `1.230.000`), the engine asks it once to rewrite, quoting the exact discrepancy; if the second draft still fails, the engine **replaces** the unverified text with a guaranteed-accurate deterministic summary.

---

## Part 3 — Deep Dive: All 15 ADRs (Presentation & Comparison)

Every architectural choice in BudgetBot is captured as an **Architecture Decision Record (ADR)** in [`docs/adr/`](./adr). Think of each section below as a presentation slide: **the problem we faced**, **why the regular approach breaks**, **what we built instead**, and **the concrete improvements**.

---

### ADR 0001 — Structured Aggregated Chunking Strategy
> *Reference: [0001-structured-aggregated-chunking.md](./adr/0001-structured-aggregated-chunking.md) | Code: [aggregator.py](../../pfm_rag/aggregator.py)*

* **The Problem:** Personal finance data is not a novel or an HR policy—it consists of hundreds or thousands of short, structured rows (`date`, `amount`, `category`, `description`). When a user asks *"How much did I spend on food in May?"*, the system needs macro-level context across the entire month.
* **The Regular Approach & Why It Fails:** Standard RAG pipelines use character splitters (like `RecursiveCharacterTextSplitter`) or embed one transaction per vector. When a user asks a question, vector search retrieves only the top 3–5 matching rows. That causes two major failures: (1) the AI never sees the full month, so any sum or average it produces is wrong, and (2) storing thousands of tiny transaction vectors bloats the vector index and wastes embedding API money.
* **Why We Chose Our Implementation:** Instead of indexing raw transactions into ChromaDB, `AggregationEngine` pre-computes monthly summaries and indexes **only** two kinds of structured chunks:
  1. **Monthly Category Chunks** (`user_id:YYYY-MM:<category_slug>`, where the slug is the category lower-cased with spaces replaced by `_`, e.g. `u1:2026-05:ăn_uống`): Contains exact SQL-grade `transaction_count`, `total_amount`, `average_amount`, `max_amount`, `min_amount`, and the top 3 largest purchases in natural Vietnamese.
  2. **Monthly Overview Chunks** (`user_id:YYYY-MM:overview`): Summarizes `total_income`, `total_expense`, `net_savings`, `savings_rate_pct`, and the full category percentage breakdown.
* **Improvements Over the Regular Approach:** Index size grows with *months × active expense categories*, not with transactions: each month yields at most 1 overview chunk + 1 chunk per expense category (≤ 9 chunks/month with the 8 canonical categories). The bundled 52-transaction, 3-month sample (`examples/sample_transactions_2026.csv`) produces 25 chunks; 500 transactions over the same 3 months would still produce ≤ 27. Every retrieved chunk preserves the whole month's context and eliminates vector bloat while keeping numbers pre-computed.

| Aspect | Regular Approach | BudgetBot Implementation |
| :--- | :--- | :--- |
| **Indexed Unit** | Raw transaction lines or arbitrary character slices | Pre-aggregated Monthly Overview + Monthly Category chunks |
| **Index Size** | Linear with every transaction ($O(N)$ vectors) | ≤ 1 + (#expense categories) chunks per month, independent of transaction count (25 chunks for the 3-month sample) |
| **Context Completeness** | AI sees only 3–5 fragmented receipts | Every retrieved chunk contains full-period totals and highlights |

---

### ADR 0002 — Dual-Path Hybrid Architecture (Deterministic SQL + Semantic RAG)
> *Reference: [0002-dual-path-deterministic-and-semantic-hybrid.md](./adr/0002-dual-path-deterministic-and-semantic-hybrid.md) | Code: [engine.py](../../pfm_rag/engine.py), [db.py](../../pfm_rag/adapters/db.py)*

* **The Problem:** Budgeting questions combine two completely different workloads: **exact math** (*"What is my total spending?"*) and **qualitative narrative** (*"Why did my spending feel higher this month?"*).
* **The Regular Approach & Why It Fails:**
  * *Pure Vector RAG* hands text snippets to an LLM and hopes it adds numbers accurately—which leads to arithmetic hallucinations.
  * *Pure Text-to-SQL* translates user questions directly into SQL queries, which frequently crashes or misinterprets Vietnamese slang, typos, and open-ended advisory questions.
* **Why We Chose Our Implementation:** `BudgetRAGEngine` runs a **Dual-Path Hybrid** pipeline on every query. Path A runs deterministic SQL aggregations (`SUM`, `AVG`, `MIN`, `MAX`, `COUNT`) inside `DatabaseAdapter.compute_period_metrics` to lock down exact numbers. Path B queries `ChromaVectorAdapter` for semantic monthly narratives. Both outputs are combined into a structured prompt so the LLM acts purely as a Vietnamese narrator, never as a calculator.
* **Improvements Over the Regular Approach:** Combines **100% mathematical precision** (from SQL) with **natural conversational reasoning** (from RAG + LLM), avoiding both LLM arithmetic errors and brittle Text-to-SQL failures.

| Aspect | Regular Approach | BudgetBot Implementation |
| :--- | :--- | :--- |
| **Who Does the Math?** | LLM guesses sums from retrieved text | Deterministic SQL engine (`SUM`, `AVG`, `MIN`, `MAX`, `COUNT`) |
| **Conversational Nuance** | Text-to-SQL returns rigid tables with no advice | Semantic ChromaDB summaries + LLM natural-language synthesis |

---

### ADR 0003 — Transaction-Level Evidence & Citation Payload
> *Reference: [0003-transaction-level-evidence-payload.md](./adr/0003-transaction-level-evidence-payload.md) | Code: [schema.py](../../pfm_rag/schema.py)*

* **The Problem:** Commercial AI finance assistants often reply with a single sentence like *"You spent 4.25M VNĐ on food."* Without showing which receipts were counted, users have no way to verify whether a refund, duplicate, or misclassified item was included—creating distrust.
* **The Regular Approach & Why It Fails:** Standard chatbots return a plain text string (`str`). Even if the backend queried a database, the UI only displays a chat bubble, forcing the user to leave the chat and manually hunt through transaction screens to double-check the AI.
* **Why We Chose Our Implementation:** We designed `BudgetResponse` in `schema.py` as a rich, typed contract. Alongside `answer` (Vietnamese text), it always returns `evidence_transactions` (actual `Transaction` objects with ID, date, amount, category, and description—the 10 most recent matching rows for single-period answers, `max(3, ⌊10/N⌋)` rows per period for N-period comparisons, plus up to 3 flagged anomalies), the `metrics` dictionary (whose `transaction_count` and totals always cover *all* matching rows), `verification_status`, `faithfulness_score`, and `execution_trace`.
* **Improvements Over the Regular Approach:** Host apps (React, React Native, or bots) can render interactive receipt cards or audit tables right under the AI's reply, giving users instant, verifiable proof.

| Aspect | Regular Approach | BudgetBot Implementation |
| :--- | :--- | :--- |
| **API Output** | Unstructured plain text string | Typed `BudgetResponse` (`answer`, `metrics`, `evidence_transactions`, `execution_trace`) |
| **Auditability** | User must manually search transaction history | Representative source records attached to every response; exact counts/totals over all rows in `metrics` |

---

### ADR 0004 — Incremental Event-Driven Re-indexing
> *Reference: [0004-incremental-event-driven-reindexing.md](./adr/0004-incremental-event-driven-reindexing.md) | Code: [engine.py](../../pfm_rag/engine.py)*

* **The Problem:** In a live budgeting app, users add, edit, recategorize, and delete transactions daily. Our vector store holds pre-aggregated monthly summaries, so whenever a transaction changes, those summaries must stay in sync.
* **The Regular Approach & Why It Fails:** Naive RAG pipelines rebuild and re-embed the entire user database whenever new data arrives. For a user with 2 years of history, adding one coffee purchase would re-embed dozens of untouched months—wasting API money, adding seconds of latency, and failing to delete vectors when a category becomes empty.
* **Why We Chose Our Implementation:** `sync_transactions`, `handle_category_correction`, and `delete_transaction` track the exact `(period, category)` pairs affected by a mutation and call `_reindex_period(..., touched_categories=...)`. Using composite chunk IDs (`user_id:YYYY-MM:category` and `user_id:YYYY-MM:overview`), the engine recomputes from the authoritative SQL store and re-embeds **only** the Monthly Overview chunk and the specific touched Category chunks. If a category or month no longer has transactions, it explicitly calls `vector_store.delete_chunk(...)` so stale summaries never linger.
* **Improvements Over the Regular Approach:** Each affected month costs one SQL read of that month plus one batched embedding call (overview + touched categories), so embedding cost per mutation is bounded and independent of how many years of history a user has. Emptied chunks are deleted, so no stale/ghost chunks remain, and re-indexing runs synchronously inside the mutating call, so the very next `ask()` already sees the change.

| Aspect | Regular Approach | BudgetBot Implementation |
| :--- | :--- | :--- |
| **Mutation Cost** | Re-embeds all historical documents ($O(\text{all months})$) | Re-embeds only Monthly Overview + touched Category chunks ($O(1)$ per affected month) |
| **Deletions / Empties** | Often leaves orphaned vectors behind | Automatically deletes emptied category/overview chunks |

---

### ADR 0005 — Vietnamese Temporal and Category Normalizer
> *Reference: [0005-vietnamese-temporal-and-category-normalizer.md](./adr/0005-vietnamese-temporal-and-category-normalizer.md) | Code: [normalizer.py](../../pfm_rag/normalizer.py)*

* **The Problem:** Real users don't type `"period=2026-10 AND category='Ăn uống'"`. They type *"Tháng trước đi cf hết bao nhiêu?"*, *"Xu hướng 3 tháng gần nhất"*, or *"Quý 2/2026 tiền trọ hết mấy triệu?"*.
* **The Regular Approach & Why It Fails:** Passing raw relative phrases straight into vector similarity search causes **temporal leakage**: *"tháng trước"* has no calendar meaning to an embedding model, so it can return receipts from any month whose wording matches. Similarly, colloquial slang like `"cf"`, `"trà sữa"`, or `"đổ xăng"` often fails to match canonical category names like `"Ăn uống"` or `"Di chuyển"`.
* **Why We Chose Our Implementation:** `VietnameseNormalizer` sits at the very front of the pipeline. Using a live clock (or an injected `reference_time` for reproducible tests), it parses Vietnamese relative days (`"hôm nay"`, `"hôm qua"`), weeks (`"tuần này/trước"`), months (`"tháng này/trước"`, `"t5/2026"`), quarters (`"quý 2/2026"`, `"quý này/trước"`), years (`"năm nay/ngoái/2026"`), and rolling windows (`"3 tháng gần nhất"`—either as a combined `LAST-3M` range or split into 3 monthly scopes for trend queries). It also maps 64 Vietnamese aliases and slang terms onto 7 of the 8 canonical categories (`Khác` is the catch-all and has no alias). The resolved dates and categories become hard SQL `WHERE` bounds on every query, and ChromaDB metadata filters: category always; period for single-month scopes without a category filter, and per month in comparisons. Year phrases are used only when no narrower month/quarter/week/day phrase is present.
* **Improvements Over the Regular Approach:** Eliminates cross-period leakage from every computed number (SQL is always bounded by exact `start_date`/`end_date`). If the LLM copied a figure from an off-period summary chunk, that figure is not in the verified fact set and is rejected by the faithfulness gate (ADR 0010). Everyday Vietnamese slang is reliably translated into strict database filters, with rich multi-scale timeframes out of the box.

| Aspect | Regular Approach | BudgetBot Implementation |
| :--- | :--- | :--- |
| **Date Handling** | Raw text passed to vector search → temporal leakage | Hard ISO `start_date`/`end_date` bounds for days, weeks, months, quarters, years, and rolling `LAST-NM` |
| **Slang Handling** | Relies on fuzzy embedding similarity | Deterministic 64-entry alias dictionary covering 7 of the 8 canonical categories (`Khác` = fallback) |

---

### ADR 0006 — Decoupled Module Packaging and Storage Adapters
> *Reference: [0006-decoupled-module-packaging-and-adapters.md](./adr/0006-decoupled-module-packaging-and-adapters.md) | Code: [pyproject.toml](../../requirements.txt), [db.py](../../pfm_rag/adapters/db.py), [vector.py](../../pfm_rag/adapters/vector.py), [app.py](../../pfm_rag/server/app.py)*

* **The Problem:** Graduation projects and prototypes often fail to reach real apps because they are written as monolithic scripts tied to a single local database or web framework. In reality, our module might be imported directly into a Python backend or called over HTTP from Next.js, React Native, or a Telegram/Zalo bot.
* **The Regular Approach & Why It Fails:** Hardcoding `sqlite3` calls, OpenAI SDK calls, and FastAPI routes together forces downstream teams to rewrite the core logic if they move to PostgreSQL, swap embedding models, or run in a non-Python stack.
* **Why We Chose Our Implementation:** We packaged `pfm_rag` as a clean installable Python library (`pyproject.toml`) built on abstract interfaces: `DatabaseAdapter`, `VectorStoreAdapter`, `LLMProvider`, and `EmbeddingProvider`. Out of the box, it provides both a thread-safe `SQLiteDatabaseAdapter` (`RLock`, plus WAL mode for file-backed databases) and a production `PostgreSQLDatabaseAdapter` (`psycopg`/`psycopg2` + `JSONB` metadata), plus an optional FastAPI REST service (`pfm_rag.server.app`) secured with API-key authentication and configurable CORS.
* **Improvements Over the Regular Approach:** True **plug-and-play portability**—import directly in Python apps, inject `PostgreSQLDatabaseAdapter(dsn=...)` in Python or set `PFM_RAG_POSTGRES_DSN` for the bundled FastAPI server, or deploy as an independent HTTP microservice for JavaScript/mobile clients without touching a single line of core RAG logic.

| Aspect | Regular Approach | BudgetBot Implementation |
| :--- | :--- | :--- |
| **Architecture** | Monolithic script tied to one DB & framework | Hexagonal adapter interfaces (`DatabaseAdapter`, `VectorStoreAdapter`, `LLMProvider`, `EmbeddingProvider`) |
| **Storage & Hosting** | Local SQLite only | SQLite (WAL) + PostgreSQL (`JSONB`) + optional FastAPI REST microservice |

---

### ADR 0007 — Multi-User Vector & Data Isolation
> *Reference: [0007-multi-user-vector-isolation.md](./adr/0007-multi-user-vector-isolation.md) | Code: [vector.py](../../pfm_rag/adapters/vector.py), [db.py](../../pfm_rag/adapters/db.py)*

* **The Problem:** Financial statements are highly sensitive personal data (governed by privacy mandates such as Vietnam Decree 13/2023/ND-CP). In a multi-user app, accidentally returning User B's spending summary to User A—or letting User B overwrite User A's transaction ID—is a critical security breach.
* **The Regular Approach & Why It Fails:** Many prototypes store all embeddings in one shared Chroma collection and treat `user_id` filtering as optional, or use a single-column `PRIMARY KEY (id)` in SQL. If two users both import `"tx_1"`, one silently overwrites the other; if a caller forgets to pass a filter, cross-tenant data leaks immediately.
* **Why We Chose Our Implementation:** We made tenant isolation **non-bypassable** at every storage boundary:
  1. `ChromaVectorAdapter` requires `user_id` on every `upsert_chunks`, `query`, and `delete_chunk` call, verifies `chunk.user_id == user_id`, and automatically injects `where={"user_id": user_id}`.
  2. Both `SQLiteDatabaseAdapter` and `PostgreSQLDatabaseAdapter` enforce a composite primary key `PRIMARY KEY (user_id, id)`.
  3. `BudgetRAGEngine.sync_transactions` rejects any transaction whose `user_id` does not match the authenticated tenant parameter.
* **Improvements Over the Regular Approach:** Eliminates cross-account data leakage and ID-collision overwrites **by design**, rather than relying on caller discipline.

| Aspect | Regular Approach | BudgetBot Implementation |
| :--- | :--- | :--- |
| **Vector Filtering** | Optional caller-supplied `where` filter | Mandatory `user_id` parameter enforced inside `ChromaVectorAdapter` |
| **SQL Primary Key** | Global `id` (risks cross-user overwrite) | Composite `PRIMARY KEY (user_id, id)` + payload ownership validation |

---

### ADR 0008 — Comparative Multi-Period Analysis Flow
> *Reference: [0008-comparative-multi-period-analysis-flow.md](./adr/0008-comparative-multi-period-analysis-flow.md) | Code: [engine.py](../../pfm_rag/engine.py)*

* **The Problem:** One of the highest-value budgeting questions is comparing spending over time: *"Did I spend more in May than April?"* or *"What is my food spending trend over the last 3 months?"*
* **The Regular Approach & Why It Fails:** Standard RAG runs a single vector search, throws chunks from multiple months into one prompt, and relies on the LLM to subtract numbers and calculate percentage changes. LLMs routinely miscalculate differences (especially negative deltas or percentage growth) or drop one of the months during retrieval.
* **Why We Chose Our Implementation:** When `VietnameseNormalizer` detects multiple timeframes or comparative keywords (`"so với"`, `"tăng"`, `"giảm"`, `"xu hướng"`, etc.), `BudgetRAGEngine` routes the query to `_build_comparative_context`. It loops across **all requested periods (2 to N)**, runs separate deterministic SQL queries per period, and computes in Python: `difference_amount` and `percentage_change` (first-listed period minus second-listed period), plus a `periods_summary` with step-wise `delta_vs_next` / `pct_vs_next`. Periods are listed in the order they were parsed—mention order for explicit periods (*"tháng 5 so với tháng 4"* → May − April), newest → oldest for rolling trends (*"xu hướng 3 tháng gần nhất"*). If only one period is named (*"so với tháng trước"*), the current (or previous) month is added automatically. It then retrieves the top-2 month-filtered chunks and evidence per period and hands the pre-computed comparison table to the LLM. `percentage_change` is reported as `0.0` when the baseline period has no spending.
* **Improvements Over the Regular Approach:** Guarantees **0% arithmetic error** on period-over-period subtraction and percentages while supporting multi-month trend comparisons seamlessly.

| Aspect | Regular Approach | BudgetBot Implementation |
| :--- | :--- | :--- |
| **Delta & % Calculation** | LLM subtracts and divides numbers in its head | Deterministic per-period SQL + Python `difference_amount` & `percentage_change` |
| **Multi-Month Trends** | Single top-K search may miss older periods | Dedicated loop querying metrics, chunks, and evidence for all 2..N periods |

---

### ADR 0009 — Statistical Anomaly Detection for Unusual Expenses
> *Reference: [0009-statistical-anomaly-detection.md](./adr/0009-statistical-anomaly-detection.md) | Code: [anomaly.py](../../pfm_rag/anomaly.py), [engine.py](../../pfm_rag/engine.py)*

* **The Problem:** Users frequently ask *"Did I have any unusual expenses this month?"* What counts as "unusual" depends completely on category context: an 850,000 VNĐ seafood dinner is a huge spike if your normal lunches are 45,000 VNĐ, whereas a 3,000,000 VNĐ rent payment that recurs every month is normal.
* **The Regular Approach & Why It Fails:** Asking an LLM *"Which transaction looks abnormal?"* over a small sample of recent rows produces arbitrary guesses—it will often flag rent simply because 3,000,000 is the biggest number, while missing genuine spikes hidden earlier in the month.
* **Why We Chose Our Implementation:** `AnomalyDetector` groups expenses **per category**, computes each category's historical mean ($\mu$) and sample standard deviation ($\sigma$), and calculates a Z-score $Z = (x - \mu) / \sigma$. Transactions with $Z \ge 2.0$ are flagged deterministically. For categories with fewer than 8 samples the threshold is lowered to $\min(2.0,\ 0.95\,(n-1)/\sqrt{n})$, because with a small sample the largest attainable z-score is $(n-1)/\sqrt{n}$ (e.g., 1.15 for $n = 3$). Categories with fewer than 3 samples have no meaningful $\sigma$, so a dominance rule applies instead: flag if the transaction is $\ge 50\%$ of the category total **and** $> 500,000\text{ VNĐ}$ (reported with a placeholder $Z = 2.0$). In chat, when the question is classified as `anomaly_check` (keywords such as *"bất thường"*, *"đột biến"*, *"lớn nhất"*, *"cao nhất"*), `_build_standard_context` runs this detector across **all transactions in the period** (not just the top-10 evidence slice) and injects the top-3 outliers into both `evidence_transactions` and the LLM prompt. `detect_anomalies()` and `GET /api/anomalies` return the full list, over one month or the entire history.
* **Baseline Caveat:** The baseline is whatever set of transactions is scanned. In a single-month scan, a lone rent payment falls under the dominance rule and **is** flagged (benchmark May 2026: rent 3,000,000 is flagged alongside the 850,000 seafood dinner at $Z = 4.01$). Over the full benchmark history, rent has a multi-month baseline and is not flagged. In intent classification, strong anomaly words (*"bất thường"*, *"đột biến"*, *"kỷ lục"*) take precedence over generic comparative words like *"tăng"* (so *"…tăng đột biến trong tháng 05/2026…"* runs anomaly detection), while explicit comparison markers (*"so với"*, *"so sánh"*, *"chênh lệch"*) or 2+ periods still route to comparison.
* **Improvements Over the Regular Approach:** Objective, category-aware statistical baselines instead of subjective LLM guessing, with zero blind spots for early-month spikes.

| Aspect | Regular Approach | BudgetBot Implementation |
| :--- | :--- | :--- |
| **Detection Method** | Subjective LLM inspection of a few rows | Category-specific Z-score ($\mu + 2\sigma$) over all transactions in the period |
| **Context Awareness** | Confuses normal large bills (rent) with spikes | Compares each purchase against its own category baseline; recurring bills read as normal once the scan has ≥ 3 samples (e.g., a full-history scan) |

---

### ADR 0010 — Post-Generation Faithfulness Verification Gate
> *Reference: [0010-faithfulness-verification-gate.md](./adr/0010-faithfulness-verification-gate.md) | Code: [verification.py](../../pfm_rag/verification.py), [engine.py](../../pfm_rag/engine.py)*

* **The Problem:** Even when given accurate SQL numbers in the prompt, an LLM can still occasionally misquote, round poorly, or invent a figure. In personal finance, a single hallucinated number destroys user trust and fails the thesis target ($\text{Faithfulness} \ge 80\%$).
* **The Regular Approach & Why It Fails:** Most RAG apps stop at prompt engineering (*"Please do not invent numbers"*). Once the LLM generates text, it goes straight to the user—meaning occasional hallucinations slip through undetected.
* **Why We Chose Our Implementation:** Every response passes through `FaithfulnessVerifier.verify(...)` before leaving `BudgetRAGEngine.ask`:
  1. **Smart Extraction:** Strips calendar dates (`15/05/2026`, `05/2026`, `năm 2026`) and bare years (`1900–2100`) so they aren't mistaken for money, then parses dot/comma currency amounts, Vietnamese shorthand (`850k`, `4.5tr`), and percentages.
  2. **Fact Cross-Check:** Verifies every extracted number against all `metrics` (including absolute deltas and category shares) and `evidence_transactions` within a rounding tolerance of max(1 VNĐ, 1% of the fact). Figures that appear only in retrieved summary chunks are *not* in the fact set, so an off-period number cannot pass.
  3. **Reflection & Hard Fallback:** If an unverified number appears, the engine triggers one reflection retry telling the LLM the exact mismatched number (2 generation attempts in total). If the LLM *still* hallucinates after retrying, `_build_deterministic_fallback_answer` **replaces** the unverified draft with a guaranteed-accurate SQL summary + evidence list (logging the `rejected_draft` in `execution_trace`). In that case `verification_status` is `failed` and `faithfulness_score` keeps the rejected draft's score, so evaluation results are never inflated by the fallback.
* **Improvements Over the Regular Approach:** Every monetary amount and percentage in the reply is checked against SQL-verified facts before it reaches the user, and a draft that fails twice is replaced in `answer`—even under an unreliable LLM. **Scope of the guarantee:** the auditor checks *values*, not *attribution* (a correct figure placed in the wrong sentence still matches a known fact), and bare integers under 4 digits without a unit or `%` (e.g., *"5 giao dịch"*) are not extracted.

| Aspect | Regular Approach | BudgetBot Implementation |
| :--- | :--- | :--- |
| **Post-Generation Check** | None (trusts LLM prompt compliance) | Automated regex + SQL fact-auditor (`FaithfulnessVerifier`) |
| **On Hallucination** | Ships wrong number to user | 1 reflection retry (2 attempts total) → hard replacement with a deterministic SQL summary |

---

### ADR 0011 — Built-in RAGAS Evaluation Harness
> *Reference: [0011-built-in-ragas-evaluation-harness.md](./adr/0011-built-in-ragas-evaluation-harness.md) | Code: [runner.py](../../pfm_rag/evaluation/runner.py), [dataset.json](../../pfm_rag/evaluation/dataset.json)*

* **The Problem:** To validate a graduation thesis scientifically, you need reproducible measurements of **Faithfulness**, **Context Precision**, and **Context Recall** over a realistic Vietnamese test set—not manual trial-and-error in temporary scripts.
* **The Regular Approach & Why It Fails:** Ad-hoc evaluation scripts outside the package drift out of sync with the code, lack standardized ground-truth metrics, and force manual copy-pasting of numbers into thesis documents.
* **Why We Chose Our Implementation:** We bundled `pfm_rag.evaluation` directly inside the module. It ships with a curated **28-question Vietnamese benchmark dataset** (`dataset.json`) spanning single-month, comparative, rolling-window, quarterly, yearly, zero-data, and anomaly queries. `EvaluationRunner` supports fast deterministic scoring out of the box as well as native **RAGAS** LLM-as-judge evaluation (`--ragas`), and includes `to_markdown_table` (`--markdown`) and `to_latex_table` (`--latex`) exporters. The benchmark runs against 33 synthetic transactions (April–May 2026) with the clock fixed at 31/05/2026 23:59:59.
* **What the Deterministic Scores Measure:** Without `--ragas`, the three scores are rule-based proxies, not RAGAS's LLM-judged definitions. **Faithfulness** is the verification gate's score: the share of numbers in the answer that match verified facts, or 1.0 when the answer contains no numbers. **Context Precision** is the share of the expected period/category labels found in the parsed query. **Context Recall** is 1 if the ground-truth figure appears among the verified facts (`metrics` + `evidence_transactions`), else 0. With `--ragas` (requires `pip install -e ".[eval]"` and an LLM judge, OpenAI by default), the RAGAS `faithfulness`, `context_precision`, and `context_recall` scores replace them.
* **Improvements Over the Regular Approach:** One command reproduces all thesis evaluation metrics and exports publication-ready Markdown and LaTeX tables directly from the live codebase.

| Aspect | Regular Approach | BudgetBot Implementation |
| :--- | :--- | :--- |
| **Reproducibility** | External, ad-hoc test scripts | Built-in `pfm_rag.evaluation` module with 28-scenario ground-truth dataset |
| **Reporting & RAGAS** | Manual table formatting | Native `--ragas` mode + automated `--markdown` and `--latex` thesis table export |

> [!IMPORTANT]
> Without `OPENAI_API_KEY`, the engine uses `MockLLMProvider`, whose answers contain no numbers, so deterministic Faithfulness is trivially 100% (a mock run currently reports 100% / 100% / 100%). Report thesis results only from a live-LLM run; the runner prints a warning in mock mode.

---

### ADR 0012 — Model Provider Defaults and Pluggable Local Fallback
> *Reference: [0012-model-provider-defaults-and-pluggable-fallback.md](./adr/0012-model-provider-defaults-and-pluggable-fallback.md) | Code: [providers.py](../../pfm_rag/adapters/providers.py), [engine.py](../../pfm_rag/engine.py)*

* **The Problem:** Cloud models (`gpt-4o-mini`, `text-embedding-3-small`) give top accuracy, but relying exclusively on cloud APIs breaks offline development, runs up costs in automated CI tests, and prevents deploying privacy-first local Vietnamese models.
* **The Regular Approach & Why It Fails:** Hardcoding `OpenAI(...)` inside business logic means you cannot run unit tests without an internet connection and paid API key, and swapping to a Vietnamese embedding model requires rewriting core files.
* **Why We Chose Our Implementation:** We defined clean `LLMProvider` and `EmbeddingProvider` interfaces. By default, `BudgetRAGEngine` uses OpenAI (`gpt-4o-mini` / `text-embedding-3-small`) with configured timeouts and retries. Setting `PFM_RAG_EMBEDDING_PROVIDER=local` switches to `SentenceTransformerEmbeddingProvider` (defaulting to `bkai-foundation-models/vietnamese-bi-encoder`) for local Vietnamese embeddings that run fully offline after a one-time model download (the LLM remains OpenAI or any injected `LLMProvider`). For CI/testing without keys, deterministic `Mock*` providers activate automatically—while `PFM_RAG_ALLOW_MOCK=false` lets production fail fast if credentials are missing.
* **Improvements Over the Regular Approach:** Fast cloud quality when online, zero-cost deterministic CI tests, and seamless offline Vietnamese embedding support via a single env variable.

| Aspect | Regular Approach | BudgetBot Implementation |
| :--- | :--- | :--- |
| **Cloud vs. Offline** | Locked to OpenAI API | OpenAI defaults + `SentenceTransformerEmbeddingProvider` (`vietnamese-bi-encoder`) |
| **Testing & Safety** | Tests fail or cost money without keys | Deterministic `Mock*` providers for CI + `PFM_RAG_ALLOW_MOCK=false` production guard |

---

### ADR 0013 — Canonical Transaction Schema and Bank Statement CSV Ingestion
> *Reference: [0013-canonical-transaction-schema-and-csv-ingestion.md](./adr/0013-canonical-transaction-schema-and-csv-ingestion.md) | Code: [schema.py](../../pfm_rag/schema.py), [csv_importer.py](../../pfm_rag/ingestion/csv_importer.py)*

* **The Problem:** Real transaction data arrives from everywhere: Vietcombank, MB Bank, TPBank, Techcombank CSV exports, app databases, and synthetic benchmarks. Vietnamese CSVs commonly include UTF-8 BOM markers from Excel, inconsistent column names (`"Số tiền ghi nợ"` vs `"Debit"`), 7 different date formats, and conflicting thousand separators (`1.000.000` vs `1,000,000.50`).
* **The Regular Approach & Why It Fails:** Writing custom dict-reading code per bank or passing untyped dictionaries across modules leads to silent parsing bugs (e.g., turning `100.000` into `100.0`, or crashing on BOM headers).
* **Why We Chose Our Implementation:** Every downstream component operates strictly on the Pydantic `Transaction` schema (`id`, `user_id`, `date`, `amount`, `category`, `description`, `wallet_type`, `is_income`, `metadata`). Alongside it, `BankCSVImporter.parse_csv` automatically strips UTF-8 BOMs, maps Vietnamese and English bank column headers, parses 7 date formats, distinguishes debit vs. credit (`is_income`), and normalizes Vietnamese/US currency strings cleanly. Rows with neither a debit nor a credit amount are skipped, missing categories default to `"Khác"`, and a date matching none of the 7 formats falls back to the import time (`datetime.now()`) rather than being rejected—validate dates upstream if strictness matters.
* **Improvements Over the Regular Approach:** Any Vietnamese bank CSV or host app database record is validated into one strongly typed contract in a single call, eliminating downstream formatting bugs.

| Aspect | Regular Approach | BudgetBot Implementation |
| :--- | :--- | :--- |
| **Data Contract** | Loose Python dicts | Validated Pydantic `Transaction` schema across all layers |
| **CSV Parsing** | Fragile single-format scripts | `BankCSVImporter` with BOM strip, VN/EN header aliases, 7 date & number normalizers |

---

### ADR 0014 — High-Level Facade API (`BudgetRAGEngine`)
> *Reference: [0014-high-level-facade-api.md](./adr/0014-high-level-facade-api.md) | Code: [engine.py](../../pfm_rag/engine.py), [__init__.py](../../pfm_rag/__init__.py)*

* **The Problem:** Even a well-engineered RAG pipeline is hard to adopt if host developers have to wire together a normalizer, SQL adapter, vector store, prompt builder, LLM client, and verification loop by hand.
* **The Regular Approach & Why It Fails:** Exposing raw pipeline stages forces every consumer (web backend, CLI, tests, evaluation harness) to duplicate 50+ lines of orchestration boilerplate—making integration slow and error-prone.
* **Why We Chose Our Implementation:** `BudgetRAGEngine` acts as a clean Facade exporting `sync_transactions()`, `ask()`, `detect_anomalies()`, `handle_category_correction()`, and `delete_transaction()`. Advanced callers can still swap individual adapters via constructor injection, while normal callers get full personal finance RAG in 3 lines of Python.
* **Improvements Over the Regular Approach:** Reduces integration effort from dozens of lines of plumbing down to one unified, Pydantic-validated entrypoint.

| Aspect | Regular Approach | BudgetBot Implementation |
| :--- | :--- | :--- |
| **Integration Surface** | Caller orchestrates 5+ internal modules manually | Single `BudgetRAGEngine` facade (`sync_transactions`, `ask`, `detect_anomalies`) |
| **Customizability** | All-or-nothing boilerplate | Defaults work out of the box; every adapter remains injectable |

---

### ADR 0015 — Smart Input Category Correction Hook
> *Reference: [0015-smart-input-category-correction-hook.md](./adr/0015-smart-input-category-correction-hook.md) | Code: [engine.py](../../pfm_rag/engine.py), [app.py](../../pfm_rag/server/app.py)*

* **The Problem:** In BudgetBot's two-pillar design, **Smart Input** auto-classifies incoming transactions (e.g., tagging a wedding gift under `"Khác"`), and **Smart Insight** answers questions about them. When a user manually corrects that tag to `"Giải trí"`, the chatbot must reflect the new category immediately.
* **The Regular Approach & Why It Fails:** Most apps update the category column in SQL and forget the vector database. As a result, SQL charts show the new total while the RAG chatbot keeps retrieving the stale pre-correction summary chunk—giving contradictory answers in the same app.
* **Why We Chose Our Implementation:** `BudgetRAGEngine.handle_category_correction(user_id, transaction_id, new_category, old_category=None)` (also exposed via `POST /api/category-correction`) updates the transaction in SQL and immediately runs `_reindex_period` on **only** the old category, the new category, and that month's overview chunk—deleting the old category chunk if it became empty.
* **Improvements Over the Regular Approach:** Keeps Smart Input and Smart Insight synchronized—re-indexing completes inside the same call, before the API responds—without coupling their architectures or re-indexing unrelated data.

| Aspect | Regular Approach | BudgetBot Implementation |
| :--- | :--- | :--- |
| **After User Recategorizes** | SQL updates, vector DB stays stale → contradictory AI answers | Event hook updates SQL + incrementally re-indexes only old/new category & overview |
| **Empty Old Category** | Old category summary remains searchable | Stale category chunk is automatically deleted from ChromaDB |

---

## Part 4 — Technical & Integration Reference

### 4.1 Codebase Map

| File | Responsibility |
| :--- | :--- |
| [pfm_rag/__init__.py](../../pfm_rag/__init__.py) | Public library exports (`BudgetRAGEngine`, schemas, utilities). |
| [pfm_rag/schema.py](../../pfm_rag/schema.py) | Pydantic models (`Transaction`, `AggregatedChunk`, `TemporalScope`, `NormalizedQuery`, `AnomalyReport`, `BudgetResponse`). |
| [pfm_rag/normalizer.py](../../pfm_rag/normalizer.py) | Vietnamese temporal expression parser, category alias dictionary, and intent classifier. |
| [pfm_rag/aggregator.py](../../pfm_rag/aggregator.py) | Monthly overview & category summary generator (`AggregationEngine`) and VND currency formatter. |
| [pfm_rag/anomaly.py](../../pfm_rag/anomaly.py) | Z-score statistical outlier detector (`AnomalyDetector`). |
| [pfm_rag/verification.py](../../pfm_rag/verification.py) | Post-generation number auditor (`FaithfulnessVerifier`). |
| [pfm_rag/engine.py](../../pfm_rag/engine.py) | Core `BudgetRAGEngine` orchestrator. |
| [pfm_rag/adapters/db.py](../../pfm_rag/adapters/db.py) | `DatabaseAdapter`, `SQLiteDatabaseAdapter`, `PostgreSQLDatabaseAdapter`. |
| [pfm_rag/adapters/vector.py](../../pfm_rag/adapters/vector.py) | `VectorStoreAdapter`, `ChromaVectorAdapter`. |
| [pfm_rag/adapters/providers.py](../../pfm_rag/adapters/providers.py) | OpenAI, local `SentenceTransformerEmbeddingProvider`, and `Mock*` adapters + `ProviderError`. |
| [pfm_rag/ingestion/csv_importer.py](../../pfm_rag/ingestion/csv_importer.py) | Bank statement CSV parser (`BankCSVImporter`). |
| [pfm_rag/server/app.py](../../pfm_rag/server/app.py) | FastAPI REST service (`create_app`, auth, CORS, endpoints). |
| [pfm_rag/evaluation/runner.py](../../pfm_rag/evaluation/runner.py) | Quantitative benchmark suite, RAGAS integration, Markdown/LaTeX exporters. |
| [examples/interactive_cli.py](../../interactive_cli.py) | Terminal chat console for interactive testing. |
| [tests/test_pfm_rag.py](../../tests/test_pfm_rag.py) | Automated unit & integration test suite (23 tests). |

---

### 4.2 REST API Endpoints ([app.py](../../pfm_rag/server/app.py))

When `PFM_RAG_API_KEY` is configured, all endpoints except `/api/health` require `X-API-Key: <key>` or `Authorization: Bearer <key>`.

| Method & Path | Purpose |
| :--- | :--- |
| `GET /api/health` | Returns service status, `db_backend` (`sqlite`/`postgresql`), `llm_mode`, `embedding_mode`, and `auth_enabled`. |
| `POST /api/transactions/sync` | Validates `user_id` ownership, saves transactions, and incrementally re-indexes affected periods/categories. |
| `POST /api/transactions/import-csv` | Parses raw bank CSV text via `BankCSVImporter` and syncs/indexes the resulting transactions. |
| `DELETE /api/transactions/{transaction_id}?user_id=...` | Deletes a transaction and updates/cleans up affected vector chunks. |
| `POST /api/chat` | Runs the full RAG pipeline (accepts optional multi-turn `history`) and returns `BudgetResponse`. |
| `GET /api/anomalies?user_id=...&period=YYYY-MM` | Runs statistical anomaly detection across all user transactions (or one month). |
| `POST /api/category-correction` | Updates a transaction's category and triggers targeted incremental re-indexing. |

---

### 4.3 Configuration Reference ([.env.example](../../.env.example))

| Variable | Default (in code) | Read by | Description |
| :--- | :--- | :--- | :--- |
| `OPENAI_API_KEY` | *(unset)* | Engine + server | OpenAI API key for `gpt-4o-mini` and `text-embedding-3-small`. |
| `PFM_RAG_EMBEDDING_PROVIDER` | *(unset)* | Engine + server | Set to `local` to use `SentenceTransformerEmbeddingProvider`. |
| `PFM_RAG_EMBEDDING_MODEL` | `bkai-foundation-models/vietnamese-bi-encoder` | Engine + server | HuggingFace model name when `PFM_RAG_EMBEDDING_PROVIDER=local`. |
| `PFM_RAG_DB_PATH` | `./data/pfm_rag.db` | Server only | Persistent SQLite file path (used when `PFM_RAG_POSTGRES_DSN` is unset). |
| `PFM_RAG_POSTGRES_DSN` | *(unset)* | Server only | PostgreSQL connection string (takes precedence over SQLite; also reads `DATABASE_URL`). |
| `PFM_RAG_CHROMA_DIR` | `./data/chroma` | Server only | Persistent ChromaDB directory (`:memory:` for ephemeral). |
| `PFM_RAG_ALLOW_MOCK` | `true` | Engine + server | Set to `false` in production to fail fast if `OPENAI_API_KEY` is missing. |
| `PFM_RAG_API_KEY` | *(unset)* | Server only | Shared secret enabling API key auth on the FastAPI server. |
| `PFM_RAG_CORS_ORIGINS` | `http://localhost:3000,http://localhost:5173` | Server only | Comma-separated allowed browser origins. |

> [!NOTE]
> **Server only** variables are read by `pfm_rag.server.app` when it builds its default engine. Constructing `BudgetRAGEngine()` directly in Python uses an **in-memory** SQLite database and an **in-memory** ChromaDB collection (data is lost when the process exits) unless you inject `db_adapter=` / `vector_adapter=`. The code does not load `.env` files itself—export the variables or use `uvicorn --env-file .env`. `.env.example` ships production-leaning values (`PFM_RAG_ALLOW_MOCK=false`, a placeholder `PFM_RAG_API_KEY`) that differ from the in-code defaults above.

---

### 4.4 Installation & Common Commands

```bash
# 1. Core library + FastAPI server + dev tools
pip install -e ".[server,dev]"

# Optional extras: PostgreSQL, local embeddings, or native RAGAS evaluation
pip install -e ".[postgres,local,eval]"

# 2. Run automated test suite (23 tests)
pytest -v

# 3. Chat interactively in the terminal with 3-month sample data
python examples/interactive_cli.py

# 4. Run the FastAPI server (interactive Swagger UI at http://localhost:8000/docs)
uvicorn pfm_rag.server.app:app --host 0.0.0.0 --port 8000 --reload

# 5. Run the 28-question benchmark and export Markdown + LaTeX thesis tables
#    (set OPENAI_API_KEY first; add --ragas for LLM-judged RAGAS scores)
python -m pfm_rag.evaluation.runner --markdown eval_report.md --latex eval_table.tex
```

---

### 4.5 Known Limitations & Design Boundaries

These behaviours are deliberate or not yet addressed. They are listed here so that every claim above can be checked against the code.

| Area | Current behaviour | Code |
| :--- | :--- | :--- |
| **Vector context period filter** | In single-period answers, the ChromaDB period filter is applied only for monthly scopes without a category filter. With a category, or for quarter/year/rolling/week/day scopes, summaries from other periods may be retrieved as narrative context. Numbers are unaffected: SQL metrics are always date-bounded, and chunk figures are not accepted by the verifier. | [engine.py](../../pfm_rag/engine.py) `_build_standard_context` |
| **Evidence size** | Capped at the 10 most recent rows (single period) or `max(3, ⌊10/N⌋)` per period (comparison), plus up to 3 anomalies. The deterministic fallback answer lists 5. | [engine.py](../../pfm_rag/engine.py) |
| **Verifier scope** | Checks amounts (≥ 4 digits, dot/comma-grouped, `k`/`tr`/`triệu`/`nghìn`, `VNĐ`/`đ` suffix) and percentages by value, within max(1 VNĐ, 1%). Does not check bare integers under 4 digits or which metric a figure is attributed to. | [verification.py](../../pfm_rag/verification.py) |
| **Intent precedence** | 6-tier priority: (1) ≥ 2 periods or explicit comparison markers (`so với`, `so sánh`, `chênh lệch`) → comparison; (2) strong anomaly words (`bất thường`, `đột biến`, `kỷ lục`) → anomaly check; (3) generic comparative words (`tăng`, `giảm`, `hơn`, …) → comparison; (4) superlatives (`lớn nhất`, `cao nhất`, …) → anomaly check; (5) metric words → metric lookup; (6) semantic search. Superlatives combined with generic comparative words therefore route to comparison, and anomaly queries that also compare periods (*"tăng đột biến so với tháng trước"*) run comparison without the anomaly detector. | [normalizer.py](../../pfm_rag/normalizer.py) `detect_intent` |
| **Small-sample anomalies** | Categories with < 3 transactions in the scanned set use the dominance rule, so a lone large bill (e.g., monthly rent) is flagged in single-month scans. | [anomaly.py](../../pfm_rag/anomaly.py) |
| **Comparison sign & zero baseline** | Delta = first-listed − second-listed period; `percentage_change = 0.0` when the baseline has no spending. | [engine.py](../../pfm_rag/engine.py) `_build_comparative_context` |
| **CSV dates** | Dates matching none of the 7 formats fall back to `datetime.now()`. | [csv_importer.py](../../pfm_rag/ingestion/csv_importer.py) |
| **Persistence defaults** | `BudgetRAGEngine()` without injected adapters is fully in-memory; only the FastAPI server persists by default. | [engine.py](../../pfm_rag/engine.py), [app.py](../../pfm_rag/server/app.py) |
| **Deterministic evaluation** | Proxy metrics (see ADR 0011); Faithfulness is trivially 100% with the mock LLM. | [runner.py](../../pfm_rag/evaluation/runner.py) |
