"""Integration tests verifying pfm_rag wired into BudgetBot FastAPI + userstore."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid

from fastapi.testclient import TestClient

from src.app import app, rag_service, userstore
from src.rag.db_adapter import BudgetBotDatabaseAdapter

client = TestClient(app)


def _auth_headers(prefix: str = "rag") -> tuple[dict[str, str], str]:
    uname = f"{prefix}_{uuid.uuid4().hex[:8]}"
    client.post(
        "/register",
        json={"full_name": "RAG Tester", "username": uname, "password": "Password123!"},
    )
    login = client.post("/login", json={"username": uname, "password": "Password123!"})
    assert login.status_code == 200, login.text
    data = login.json()
    return {"Authorization": f"Bearer {data['access_token']}"}, data["user_id"]


def test_health_reports_rag_status():
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["rag"]["enabled"] is True
    assert body["rag"]["llm_mode"] in ("mock", "live")
    assert "llm_framework" in body["rag"]
    assert "llm_provider" in body["rag"]


def test_db_adapter_signed_amount_and_date_boundaries(tmp_path):
    from src.adapters.userstore import SQLiteUserStore

    store = SQLiteUserStore(str(tmp_path / "adapter.db"))
    uid = "u_adapter"
    store.add_transaction(uid, {"date": "2026-03-31", "description": "Dinner", "amount": -250000.0, "category": "Food"})
    store.add_transaction(uid, {"date": "2026-04-01", "description": "Salary", "amount": 15000000.0, "category": "Income"})
    store.add_transaction(uid, {"date": "2026-04-05", "description": "Rent transfer", "amount": -3000000.0, "category": "Transfer"})
    store.add_transaction(uid, {"date": "2026-04-10", "description": "Friend repaid", "amount": 500000.0, "category": "Transfer"})

    adapter = BudgetBotDatabaseAdapter(store)
    mar_txs = adapter.get_transactions(uid, datetime(2026, 3, 1), datetime(2026, 3, 31, 23, 59, 59))
    assert len(mar_txs) == 1
    assert mar_txs[0].amount == 250000.0
    assert mar_txs[0].is_income is False

    apr_metrics = adapter.compute_period_metrics(uid, datetime(2026, 4, 1), datetime(2026, 4, 30, 23, 59, 59))
    assert apr_metrics["total_income"] == 15500000.0
    assert apr_metrics["total_expense"] == 3000000.0
    assert apr_metrics["net_savings"] == 12500000.0


def test_upload_crud_chat_and_incremental_sync_flow():
    headers, uid = _auth_headers("flow")

    # 1. Upload CSV across 2026-03 and 2026-04
    csv_bytes = (
        b"date,description,amount\n"
        b"2026-03-05,Highlands Coffee,-150000\n"
        b"2026-03-10,Netflix monthly subscription,-260000\n"
        b"2026-03-25,Salary deposit payroll,20000000\n"
        b"2026-04-05,Highlands Coffee,-200000\n"
        b"2026-04-08,Grab bike,-100000\n"
    )
    up = client.post("/upload", headers=headers, files={"file": ("stmt.csv", csv_bytes, "text/csv")})
    assert up.status_code == 200, up.text
    assert up.json()["rows_inserted"] == 5

    # 2. Ask Vietnamese Food query for 03/2026 -> SQL + evidence + verification
    r_food = client.post("/chat", headers=headers, json={"message": "Tháng 03/2026 tôi chi bao nhiêu tiền ăn uống?"})
    assert r_food.status_code == 200, r_food.text
    d_food = r_food.json()
    assert d_food["metrics"]["total_expense"] == 150000.0
    assert d_food["verification_status"] in ("passed", "corrected", "failed")
    assert len(d_food["evidence_transactions"]) == 1
    assert d_food["evidence_transactions"][0]["amount"] == -150000.0

    # 3. Ask English query with YYYY-MM
    r_en = client.post("/chat", headers=headers, json={"message": "How much did I spend on Subscriptions in 2026-03?"})
    assert r_en.status_code == 200
    assert r_en.json()["metrics"]["total_expense"] == 260000.0

    # 4. Ask Income query
    r_inc = client.post("/chat", headers=headers, json={"message": "Tổng thu nhập tháng 03/2026 của tôi là bao nhiêu?"})
    assert r_inc.status_code == 200
    assert r_inc.json()["metrics"]["total_income"] == 20000000.0
    assert r_inc.json()["evidence_transactions"][0]["category"] == "Income"
    assert r_inc.json()["evidence_transactions"][0]["amount"] == 20000000.0

    # 5. Ask comparative query across two months
    r_cmp = client.post("/chat", headers=headers, json={"message": "So sánh chi tiêu tháng 04/2026 với tháng 03/2026"})
    assert r_cmp.status_code == 200
    assert r_cmp.json()["metrics"]["difference_amount"] == (300000.0 - 410000.0)

    # 6. Create via POST /transactions + verify sync
    c_res = client.post(
        "/transactions",
        headers=headers,
        json={"date": "2026-03-18", "description": "Pho Bo", "amount": -50000.0, "category": "Food"},
    )
    assert c_res.status_code == 201
    created_id = c_res.json()["transaction"]["id"]

    r_food2 = client.post("/chat", headers=headers, json={"message": "Tháng 03/2026 tôi chi bao nhiêu tiền ăn uống?"})
    assert r_food2.json()["metrics"]["total_expense"] == 200000.0

    # 7. Update category & move month via PUT /transactions/{id}
    u_res = client.put(
        f"/transactions/{created_id}",
        headers=headers,
        json={"date": "2026-04-12", "category": "Transport"},
    )
    assert u_res.status_code == 200

    r_food_after_move = client.post("/chat", headers=headers, json={"message": "Tháng 03/2026 tôi chi bao nhiêu tiền ăn uống?"})
    assert r_food_after_move.json()["metrics"]["total_expense"] == 150000.0
    r_tr_apr = client.post("/chat", headers=headers, json={"message": "Tháng 04/2026 tôi đi grab hết bao nhiêu?"})
    assert r_tr_apr.json()["metrics"]["total_expense"] == 150000.0

    # 8. Delete via DELETE /transactions/{id}
    d_res = client.delete(f"/transactions/{created_id}", headers=headers)
    assert d_res.status_code == 200
    r_tr_after_del = client.post("/chat", headers=headers, json={"message": "Tháng 04/2026 tôi đi grab hết bao nhiêu?"})
    assert r_tr_after_del.json()["metrics"]["total_expense"] == 100000.0

    # 9. Batch insert & chat/transaction hook
    b_res = client.post(
        "/transactions/batch",
        headers=headers,
        json={
            "transactions": [
                {"date": "2026-03-22", "description": "Lotteria", "amount": -100000.0, "category": "Food"}
            ]
        },
    )
    assert b_res.status_code == 200
    r_food_batch = client.post("/chat", headers=headers, json={"message": "Tháng 03/2026 tôi chi bao nhiêu tiền ăn uống?"})
    assert r_food_batch.json()["metrics"]["total_expense"] == 250000.0

    ct_res = client.post("/chat/transaction", headers=headers, json={"message": "Ăn xôi 50k ngày 2026-03-29"})
    assert ct_res.status_code == 200 and ct_res.json()["status"] == "saved"
    r_food_ct = client.post("/chat", headers=headers, json={"message": "Tháng 03/2026 tôi chi bao nhiêu tiền ăn uống?"})
    assert r_food_ct.json()["metrics"]["total_expense"] == 300000.0


def test_lazy_backfill_caps_coach_anomalies_and_isolation():
    headers_a, uid_a = _auth_headers("userA")
    headers_b, uid_b = _auth_headers("userB")

    now_ym = datetime.now(timezone.utc).strftime("%Y-%m")
    # Insert directly into userstore bypassing API routes to verify lazy backfill
    userstore.add_transaction(uid_a, {"date": f"{now_ym}-02", "description": "Com", "amount": -40000.0, "category": "Food"})
    userstore.add_transaction(uid_a, {"date": f"{now_ym}-03", "description": "Pho", "amount": -45000.0, "category": "Food"})
    userstore.add_transaction(uid_a, {"date": f"{now_ym}-04", "description": "Bun", "amount": -50000.0, "category": "Food"})
    userstore.add_transaction(uid_a, {"date": f"{now_ym}-05", "description": "Party Seafood", "amount": -2500000.0, "category": "Food"})

    client.post("/caps", headers=headers_a, json={"category": "Food", "amount": 2000000.0})

    # User A chat triggers lazy backfill & injects budget_caps
    r_a = client.post("/chat", headers=headers_a, json={"message": "Tháng này tiền ăn uống thế nào?"})
    assert r_a.status_code == 200
    body_a = r_a.json()
    assert body_a["metrics"]["total_expense"] == 2635000.0
    assert body_a["metrics"]["budget_caps"]["Food"]["limit"] == 2000000.0
    assert body_a["metrics"]["budget_caps"]["Food"]["remaining"] == -635000.0

    # User B remains strictly isolated
    r_b = client.post("/chat", headers=headers_b, json={"message": "Tháng này tôi tiêu hết bao nhiêu?"})
    assert r_b.status_code == 200
    assert r_b.json()["metrics"]["total_expense"] == 0.0

    # Anomalies endpoint
    anom_res = client.get(f"/rag/anomalies?period={now_ym}", headers=headers_a)
    assert anom_res.status_code == 200
    anomalies = anom_res.json()["anomalies"]
    assert len(anomalies) >= 1
    assert any(a["description"] == "Party Seafood" for a in anomalies)

    # Coach endpoint returns valid JSON contract + anomalies
    coach_res = client.get("/coach", headers=headers_a)
    assert coach_res.status_code == 200
    coach_body = coach_res.json()
    assert isinstance(coach_body["insights"], list) and len(coach_body["insights"]) >= 1
    assert isinstance(coach_body["suggested_caps"], list)
    assert isinstance(coach_body["chartData"], list)
    assert isinstance(coach_body["anomalies"], list)

    # Explicit reindex endpoint
    reidx_res = client.post("/rag/reindex", headers=headers_a)
    assert reidx_res.status_code == 200
    assert reidx_res.json()["chunks_indexed"] >= 2
    assert rag_service.engine.vector_store.has_user_chunks(uid_a) is True


def test_langchain_provider_chat_and_structured_coach(tmp_path):
    from langchain_core.runnables import RunnableLambda
    from pfm_rag.adapters.providers import LangChainLLMProvider, MockEmbeddingProvider
    from pfm_rag.adapters.vector import ChromaVectorAdapter
    from pfm_rag.engine import BudgetRAGEngine
    from pfm_rag.normalizer import VietnameseNormalizer
    from src.adapters.userstore import SQLiteUserStore
    from src.rag.service import BudgetBotRAGService

    db_file = tmp_path / "lc_service.db"
    store = SQLiteUserStore(str(db_file))
    try:
        uid = "u_lc_service"
        store.add_transaction(
            uid,
            {"date": "2026-05-10", "description": "Com tam", "amount": -120000.0, "category": "Food"},
        )

        emit_invalid = {"flag": False}

        def _fake_model(prompt_val):
            text = str(prompt_val)
            if "BudgetBot Financial Coach" in text:
                if emit_invalid["flag"]:
                    return "not json at all"
                return (
                    '<thought>thinking...</thought>\n```json\n'
                    '{"insights": [{"title": "Chi tieu Food hop ly", "description": "Ban da chi 120.000 VND.", '
                    '"type": "POSITIVE", "actionable_steps": "Tiep tuc duy tri"}], '
                    '"suggested_caps": [{"category": "food", "suggested_cap": "1500000", "reason": "Ngan sach an uong"}]}\n'
                    "```"
                )
            return "<thought>check</thought>Tháng 05/2026 bạn đã chi 120.000 VNĐ cho Food."

        emb = MockEmbeddingProvider()
        lc_llm = LangChainLLMProvider(chat_model=RunnableLambda(_fake_model), provider="langchain_test")
        engine = BudgetRAGEngine(
            db_adapter=BudgetBotDatabaseAdapter(store),
            vector_adapter=ChromaVectorAdapter(embedding_provider=emb, collection_name=f"bb_lc_{id(emb)}"),
            llm_provider=lc_llm,
            embedding_provider=emb,
            normalizer=VietnameseNormalizer(reference_time=datetime(2026, 5, 31), taxonomy="budgetbot"),
        )
        svc = BudgetBotRAGService(store, engine=engine, chroma_dir=":memory:")

        health = svc.health_info()
        assert health["llm_mode"] == "live"
        assert health["llm_framework"] == "langchain"
        assert health["llm_provider"] == "langchain_test"

        chat_res = svc.chat(uid, "Tháng 05/2026 tôi chi bao nhiêu ăn uống?")
        assert chat_res["verification_status"] == "passed"
        assert chat_res["execution_trace"]["llm_framework"] == "langchain"
        assert chat_res["metrics"]["total_expense"] == 120000.0

        coach_res = svc.generate_coach_insights(
            user_id=uid,
            curr_totals={"Food": 120000.0},
            prev_totals={},
            current_month_str="2026-05",
            prev_month_str="2026-04",
        )
        assert coach_res["insights"][0]["title"] == "Chi tieu Food hop ly"
        assert coach_res["insights"][0]["type"] == "positive"
        assert coach_res["insights"][0]["actionable_steps"] == ["Tiep tuc duy tri"]
        assert coach_res["suggested_caps"][0]["category"] == "Food"
        assert coach_res["suggested_caps"][0]["suggested_cap"] == 1500000.0

        # Invalid JSON from LangChain falls back cleanly to deterministic insights
        emit_invalid["flag"] = True
        fallback_coach = svc.generate_coach_insights(
            user_id=uid,
            curr_totals={"Food": 120000.0},
            prev_totals={},
            current_month_str="2026-05",
            prev_month_str="2026-04",
        )
        assert len(fallback_coach["insights"]) >= 1
        assert "Food" in fallback_coach["insights"][0]["title"]
    finally:
        store.conn.close()


def test_chat_returns_502_on_provider_error():
    from pfm_rag.adapters.providers import ProviderError

    headers, _ = _auth_headers("err502")
    orig_llm = rag_service.engine.llm

    class _FailingLLM:
        def generate(self, prompt, system_prompt=None):
            raise ProviderError("Upstream LLM unreachable")

    rag_service.engine.llm = _FailingLLM()
    try:
        res = client.post("/chat", headers=headers, json={"message": "Tháng này chi bao nhiêu?"})
        assert res.status_code == 502
        assert "Upstream LLM unreachable" in res.json()["detail"]
    finally:
        rag_service.engine.llm = orig_llm


def test_auto_recovers_from_embedding_dimension_switch(tmp_path):
    """Switching embedding models on an existing ChromaDB dir must auto-reset and reindex cleanly."""
    from pfm_rag.adapters.providers import MockEmbeddingProvider, MockLLMProvider
    from pfm_rag.adapters.vector import ChromaVectorAdapter
    from pfm_rag.engine import BudgetRAGEngine
    from pfm_rag.normalizer import VietnameseNormalizer
    from src.adapters.userstore import SQLiteUserStore
    from src.rag.service import BudgetBotRAGService

    db_file = str(tmp_path / "dim_switch.db")
    chroma_dir = str(tmp_path / "chroma_persist")
    store = SQLiteUserStore(db_file)
    try:
        uid = "u_dim_switch"
        store.add_transaction(uid, {"date": "2026-04-10", "description": "Com", "amount": -100000.0, "category": "Food"})
        store.add_transaction(uid, {"date": "2026-05-10", "description": "Pho", "amount": -250000.0, "category": "Food"})

        # 1. Index using 384-dim embeddings (e.g. Mock or MiniLM)
        emb_384 = MockEmbeddingProvider(dim=384)
        engine_1 = BudgetRAGEngine(
            db_adapter=BudgetBotDatabaseAdapter(store),
            vector_adapter=ChromaVectorAdapter(
                embedding_provider=emb_384,
                collection_name="budgetbot_dim_test",
                persist_directory=chroma_dir,
            ),
            llm_provider=MockLLMProvider(),
            embedding_provider=emb_384,
            normalizer=VietnameseNormalizer(reference_time=datetime(2026, 5, 31), taxonomy="budgetbot"),
        )
        svc_1 = BudgetBotRAGService(store, engine=engine_1, chroma_dir=chroma_dir)
        assert svc_1.reindex_user(uid) >= 2

        # 2. Reopen the SAME persistent ChromaDB directory with a 768-dim embedding provider
        emb_768 = MockEmbeddingProvider(dim=768)
        engine_2 = BudgetRAGEngine(
            db_adapter=BudgetBotDatabaseAdapter(store),
            vector_adapter=ChromaVectorAdapter(
                embedding_provider=emb_768,
                collection_name="budgetbot_dim_test",
                persist_directory=chroma_dir,
            ),
            llm_provider=MockLLMProvider(),
            embedding_provider=emb_768,
            normalizer=VietnameseNormalizer(reference_time=datetime(2026, 5, 31), taxonomy="budgetbot"),
        )
        svc_2 = BudgetBotRAGService(store, engine=engine_2, chroma_dir=chroma_dir)

        # Comparative query (same path as reported crash) must auto-reset, reindex, and succeed
        res = svc_2.chat(uid, "So sánh chi tiêu tháng 05/2026 với tháng 04/2026")
        assert res["metrics"]["difference_amount"] == 150000.0
        assert res["verification_status"] == "passed"
    finally:
        store.conn.close()


def test_sqlite_to_postgres_migration_is_idempotent(tmp_path):
    """Verify scripts/migrate_sqlite_to_postgres.py copies users/txns/caps once and skips duplicates on rerun."""
    import sqlite3
    from scripts.migrate_sqlite_to_postgres import migrate_sqlite_to_postgres

    sqlite_file = str(tmp_path / "src.db")
    sconn = sqlite3.connect(sqlite_file)
    sconn.executescript(
        """
        CREATE TABLE users (id TEXT PRIMARY KEY, username TEXT UNIQUE, full_name TEXT, password_hash TEXT);
        CREATE TABLE transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id TEXT, txn_date TEXT,
            description TEXT, amount REAL, category TEXT, confidence TEXT, engine TEXT
        );
        CREATE TABLE budget_caps (user_id TEXT, category TEXT, amount REAL, UNIQUE(user_id, category));
        INSERT INTO users VALUES ('u1', 'alice', 'Alice', 'hash1');
        INSERT INTO transactions (user_id, txn_date, description, amount, category, confidence, engine)
        VALUES ('u1', '2026-05-01', 'Pho Bo', -50000.0, 'Food', 'high', 'nlp_linear_svc');
        INSERT INTO transactions (user_id, txn_date, description, amount, category, confidence, engine)
        VALUES ('u1', '2026-05-01', 'Pho Bo', -50000.0, 'Food', 'high', 'nlp_linear_svc');
        INSERT INTO budget_caps VALUES ('u1', 'Food', 2000000.0);
        """
    )
    sconn.commit()
    sconn.close()

    # In-memory fake PostgreSQL connection
    pg_users: list[tuple] = []
    pg_txns: list[tuple] = []
    pg_caps: dict[tuple[str, str], float] = {}

    class _FakePgCursor:
        def __init__(self):
            self._rows = []

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params=None):
            s = " ".join(sql.split()).lower()
            if s.startswith("create table"):
                self._rows = []
            elif "select 1 from users" in s:
                uid, uname = params
                self._rows = [(1,)] if any(u[0] == uid or u[1] == uname for u in pg_users) else []
            elif s.startswith("insert into users"):
                pg_users.append(tuple(params))
            elif "select user_id, txn_date, description, amount, category from transactions" in s:
                self._rows = [(t[0], t[1], t[2], t[3], t[4]) for t in pg_txns]
            elif s.startswith("insert into transactions"):
                pg_txns.append(tuple(params))
            elif s.startswith("insert into budget_caps"):
                pg_caps[(params[0], params[1])] = params[2]

        def fetchone(self):
            return self._rows[0] if self._rows else None

        def fetchall(self):
            return list(self._rows)

    class _FakePgConn:
        def cursor(self):
            return _FakePgCursor()

    fake_pg = _FakePgConn()
    r1 = migrate_sqlite_to_postgres(sqlite_file, "postgresql://unused", pg_conn=fake_pg)
    assert r1 == {
        "users_inserted": 1,
        "users_skipped": 0,
        "transactions_inserted": 2,
        "transactions_skipped": 0,
        "caps_upserted": 1,
    }
    assert len(pg_txns) == 2  # Preserves legitimate duplicate same-day transactions

    # Second run must skip existing user and both transactions cleanly
    r2 = migrate_sqlite_to_postgres(sqlite_file, "postgresql://unused", pg_conn=fake_pg)
    assert r2["users_inserted"] == 0 and r2["users_skipped"] == 1
    assert r2["transactions_inserted"] == 0 and r2["transactions_skipped"] == 2
    assert r2["caps_upserted"] == 1
    assert len(pg_txns) == 2


def test_postgres_userstore_connection_pool_and_db_adapter():
    """Verify PostgresUserStore uses ThreadedConnectionPool and works with BudgetBotDatabaseAdapter."""
    import psycopg2
    from src.adapters.userstore import PostgresUserStore

    returned: list[bool] = []

    class _FakeCursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def execute(self, sql, params=None):
            pass

        def fetchall(self):
            return [(1, "2026-05-10", "Banh mi", -35000.0, "Food", "high", "nlp_linear_svc")]

    class _FakeConn:
        closed = 0
        autocommit = False

        def cursor(self):
            return _FakeCursor()

    class _FakePool:
        def getconn(self):
            return _FakeConn()

        def putconn(self, conn, close=False):
            returned.append(close)

        def closeall(self):
            pass

    store = PostgresUserStore.__new__(PostgresUserStore)
    store.url = "postgresql://localhost/test"
    store._psycopg2 = psycopg2
    store._pool = _FakePool()

    adapter = BudgetBotDatabaseAdapter(store)
    txs = adapter.get_transactions("u1", datetime(2026, 5, 1), datetime(2026, 5, 31), category="Food")
    assert len(txs) == 1
    assert txs[0].amount == 35000.0 and txs[0].is_income is False
    assert returned == [False]


def test_comparative_query_embeds_once_and_survives_embedding_outage(tmp_path):
    """Comparative queries should embed the query once and fall back to SQL if embeddings fail."""
    from pfm_rag.adapters.providers import MockEmbeddingProvider, MockLLMProvider, ProviderError
    from pfm_rag.adapters.vector import ChromaVectorAdapter
    from pfm_rag.engine import BudgetRAGEngine
    from pfm_rag.normalizer import VietnameseNormalizer
    from src.adapters.userstore import SQLiteUserStore

    store = SQLiteUserStore(str(tmp_path / "comp_embed.db"))
    try:
        uid = "u_comp_once"
        store.add_transaction(uid, {"date": "2026-04-10", "description": "Com", "amount": -100000.0, "category": "Food"})
        store.add_transaction(uid, {"date": "2026-05-10", "description": "Pho", "amount": -150000.0, "category": "Food"})

        class _CountingEmb(MockEmbeddingProvider):
            def __init__(self):
                super().__init__(dim=384)
                self.single_calls = 0
                self.fail_single = False

            def embed_text(self, text: str):
                self.single_calls += 1
                if self.fail_single:
                    raise ProviderError("Embedding server timed out")
                return super().embed_text(text)

        emb = _CountingEmb()
        engine = BudgetRAGEngine(
            db_adapter=BudgetBotDatabaseAdapter(store),
            vector_adapter=ChromaVectorAdapter(embedding_provider=emb, collection_name="test_comp_once"),
            llm_provider=MockLLMProvider(),
            embedding_provider=emb,
            normalizer=VietnameseNormalizer(reference_time=datetime(2026, 5, 20), taxonomy="budgetbot"),
        )
        engine.reindex_user(uid)
        assert emb.single_calls == 0

        resp = engine.ask(uid, "Tóm tắt xu hướng chi tiêu giúp tôi")
        assert emb.single_calls == 1
        assert resp.metrics["difference_amount"] == 50000.0

        # Embedding outage must NOT break SQL-verified chat
        emb.fail_single = True
        resp2 = engine.ask(uid, "Tóm tắt xu hướng chi tiêu giúp tôi")
        assert resp2.metrics["difference_amount"] == 50000.0
        assert resp2.answer
    finally:
        store.conn.close()


def test_llm_retry_timeout_falls_back_to_deterministic_summary(tmp_path):
    """If attempt 1 triggers a retry and attempt 2 fails with ProviderError, return deterministic summary."""
    from pfm_rag.adapters.providers import MockEmbeddingProvider, ProviderError
    from pfm_rag.adapters.vector import ChromaVectorAdapter
    from pfm_rag.engine import BudgetRAGEngine
    from pfm_rag.normalizer import VietnameseNormalizer
    from src.adapters.userstore import SQLiteUserStore

    store = SQLiteUserStore(str(tmp_path / "llm_retry_fb.db"))
    try:
        uid = "u_retry_fb"
        store.add_transaction(uid, {"date": "2026-05-10", "description": "Pho", "amount": -150000.0, "category": "Food"})

        class _FlakyRetryLLM:
            def __init__(self):
                self.calls = 0

            def generate(self, prompt: str, system_prompt=None):
                self.calls += 1
                if self.calls == 1:
                    return "Tháng này bạn đã chi 999.999đ."
                raise ProviderError("Upstream tunnel timeout on retry")

        emb = MockEmbeddingProvider()
        engine = BudgetRAGEngine(
            db_adapter=BudgetBotDatabaseAdapter(store),
            vector_adapter=ChromaVectorAdapter(embedding_provider=emb, collection_name="test_retry_fb"),
            llm_provider=_FlakyRetryLLM(),
            embedding_provider=emb,
            normalizer=VietnameseNormalizer(reference_time=datetime(2026, 5, 20), taxonomy="budgetbot"),
        )
        resp = engine.ask(uid, "Tháng này chi bao nhiêu?")
        assert resp.verification_status == "failed"
        assert "150.000 VNĐ" in resp.answer
    finally:
        store.conn.close()
