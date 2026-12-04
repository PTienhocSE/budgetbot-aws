"""Unit tests for NLP Transaction Predictor interface (KAN-16 / FR-10)."""
import pytest
from src.nlp.predictor import predict_transaction, get_models


class TestPredictTransactionInterface:
    def test_predict_standard_categories(self):
        """Verify standard Vietnamese banking queries are classified into expected categories."""
        samples = [
            ("Thanh toan tien dien EVN thang 05", "Utilities"),
            ("GrabBike di lam tu nha den cty", "Transport"),
            ("Highlands Coffee Nguyen Trai mua ca phe", "Food"),
            ("Shopee VN don hang ao khoac", "Shopping"),
            ("Tiem thuoc Long Chau mua thuoc cam", "Health"),
            ("Ve xem phim CGV Cinemas", "Entertainment"),
            ("Netflix monthly subscription Standard", "Subscriptions"),
            ("Nhan luong thang 05 cong ty FPT", "Income"),
            ("Chuyen tien tra phong tro thang 05", "Utilities"),
            ("Chuyen khoan den Nguyen Van A", "Transfer"),
        ]

        for desc, expected_cat in samples:
            res = predict_transaction(desc)
            assert "category" in res
            assert "confidence" in res
            assert "confidence_level" in res
            assert "engine" in res
            assert res["confidence_level"] in ("high", "medium", "low")
            assert 0.0 <= res["confidence"] <= 1.0
            assert res["category"] == expected_cat

    def test_predict_empty_or_whitespace_input(self):
        """Verify empty string returns Other with low confidence."""
        res = predict_transaction("")
        assert res["category"] == "Other"
        assert res["confidence_level"] == "low"

        res_spaces = predict_transaction("     ")
        assert res_spaces["category"] == "Other"
        assert res_spaces["confidence_level"] == "low"

    def test_predict_opaque_code_fallback(self):
        """Verify opaque bank codes return Other."""
        res = predict_transaction("FT2601029484910")
        assert res["category"] == "Other"

    def test_predict_income_amount_heuristic(self):
        """Verify positive amount with salary keywords ensures Income category."""
        res = predict_transaction("Chuyen khoan luong thang 05", amount=15000000)
        assert res["category"] == "Income"
        assert res["confidence"] >= 0.85


class TestFastAPIPredictIntegration:
    @pytest.fixture
    def test_client(self):
        from fastapi.testclient import TestClient
        from src.app import app
        return TestClient(app)

    def test_fastapi_predict_endpoint(self, test_client):
        """Verify POST /predict returns correct schema and predictions."""
        response = test_client.post(
            "/predict",
            json={"description": "Highlands Coffee Landmark 81", "amount": -65000},
        )
        assert response.status_code == 200
        data = response.json()
        assert "category" in data
        assert "confidence" in data
        assert "confidence_level" in data
        assert data["category"] == "Food"
        assert data["confidence_level"] in ("high", "medium", "low")

    def test_fastapi_predict_batch_endpoint(self, test_client):
        """Verify POST /predict/batch handles multiple transaction descriptions."""
        payload = {
            "items": [
                {"description": "Tien dien EVN thang 5", "amount": -450000},
                {"description": "Nhan luong thang 5", "amount": 20000000},
                {"description": "GrabBike ve nha", "amount": -32000},
            ]
        }
        response = test_client.post("/predict/batch", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert "predictions" in data
        assert len(data["predictions"]) == 3
        cats = [p["category"] for p in data["predictions"]]
        assert cats == ["Utilities", "Income", "Transport"]

    def test_nlp_ai_adapter(self):
        """Verify NLPAI adapter satisfies the AI interface."""
        from src.adapters.ai import NLPAI
        adapter = NLPAI()
        result = adapter.categorize("Cơm tấm sườn bì chả", amount=-45000)
        assert result["category"] == "Food"
        assert result["confidence"] in ("high", "medium", "low")
        assert "confidence_score" in result
        assert result["engine"] in ("logistic_regression", "linear_svc", "nlp_ml", "fallback_keyword", "food_intent_heuristic")

    def test_accent_insensitive_and_street_food_predictions(self):
        """Verify accented Vietnamese inputs and street food slang are correctly categorized."""
        samples = [
            ("ăn trưa", -50000, "Food"),
            ("an trua", 50000, "Food"),
            ("mua xoi het 20k", 20000, "Food"),
            ("ck 5k tien xoi", 5000, "Food"),
            ("ck tien tra sua", -35000, "Food"),
            ("chuyển khoản ăn xôi", -20000, "Food"),
            ("chuyển khoản 50k tiền nhậu cho Tùng", -50000, "Food"),
            ("chuyển khoản mua đồ", -150000, "Shopping"),
            ("ck tiền mua hoa tặng quà", -30000, "Shopping"),
            ("CK mừng cưới bạn thân", -500000, "Shopping"),
            ("Bách Hóa Xanh mua thịt cá rau củ", -180000, "Food"),
            ("chuyển khoản trả nợ bạn", -500000, "Transfer"),
            ("mua banh mi 15k", None, "Food"),
            ("tiền điện EVN", -450000, "Utilities"),
            ("tiền thuê nhà tháng 05", -4500000, "Utilities"),
        ]
        for desc, amt, exp_cat in samples:
            res = predict_transaction(desc, amount=amt)
            assert res["category"] == exp_cat
            assert res["confidence_level"] in ("high", "medium")

    def test_local_ai_transfer_vs_consumption_priority(self):
        """Verify LocalAI prioritizes consumption purpose over generic 'chuyển khoản' keyword."""
        from src.adapters.ai import LocalAI
        local = LocalAI()
        assert local.categorize("chuyển khoản ăn xôi", -20000, "2026-11-27")["category"] == "Food"
        assert local.categorize("chuyển khoản mua đồ", -150000, "2026-11-27")["category"] == "Shopping"
        assert local.categorize("ck tiền mua hoa tặng quà", -30000, "2026-11-27")["category"] == "Shopping"
        assert local.categorize("CK mừng cưới bạn", -500000, "2026-11-27")["category"] == "Shopping"
        assert local.categorize("lì xì cho cháu", -200000, "2026-11-27")["category"] == "Shopping"
        assert local.categorize("Bách Hóa Xanh mua thịt cá", -150000, "2026-11-27")["category"] == "Food"
        assert local.categorize("chuyển khoản 50k tiền nhậu cho Tùng", -50000, "2026-11-27")["category"] == "Food"
        assert local.categorize("chuyển khoản trả nợ bạn", -500000, "2026-11-27")["category"] == "Transfer"
        assert local.categorize("chuyển khoản đến Nguyễn Văn A", -500000, "2026-11-27")["category"] == "Transfer"
        assert local.categorize("Chuyen tien tra phong tro thang 05", -4500000, "2026-11-27")["category"] == "Utilities"

    def test_chat_transaction_slang_parsing(self, test_client):
        """Verify _parse_chat_txn via POST /chat/transaction handles Vietnamese slang amounts and categories."""
        from src.auth import create_access_token
        token = create_access_token({"sub": "test-user-001"})
        headers = {"Authorization": f"Bearer {token}"}

        cases = [
            ("ăn trưa 50k", -50000.0, "Food"),
            ("mua áo Zara 5 củ", -5000000.0, "Shopping"),
            ("tiền điện 1.2 triệu", -1200000.0, "Utilities"),
        ]
        for msg, exp_amt, exp_cat in cases:
            resp = test_client.post("/chat/transaction", json={"message": msg}, headers=headers)
            assert resp.status_code == 200
            data = resp.json()
            assert data["status"] == "saved"
            txn = data["transaction"]
            assert txn["amount"] == exp_amt
            assert txn["category"] == exp_cat

    def test_chat_transaction_edit_and_delete(self, test_client):
        """Verify POST /chat/transaction supports editing and deleting transactions in natural language."""
        import uuid
        from src.auth import create_access_token
        uid = f"chat-crud-{uuid.uuid4().hex[:8]}"
        token = create_access_token({"sub": uid})
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Add two transactions
        r1 = test_client.post("/chat/transaction", json={"message": "ăn xôi 50k ngày 27-11-2026"}, headers=headers)
        assert r1.status_code == 200
        assert r1.json()["status"] == "saved"
        assert r1.json()["transaction"]["date"] == "2026-11-27"
        assert r1.json()["transaction"]["amount"] == -50000.0

        r2 = test_client.post("/chat/transaction", json={"message": "ăn xôi 30k ngày 26-11-2026"}, headers=headers)
        assert r2.status_code == 200
        assert r2.json()["status"] == "saved"

        # 2. Ambiguous delete when omitting date & amount across two distinct "ăn xôi" txns
        r_amb = test_client.post("/chat/transaction", json={"message": "xoá giao dịch ăn xôi"}, headers=headers)
        assert r_amb.status_code == 200
        assert r_amb.json()["status"] == "ambiguous"
        assert len(r_amb.json()["candidates"]) == 2

        # 3. Specific edit: change "ăn xôi 50k ngày 27-11-2026" -> "ăn phở 60k"
        r_edit = test_client.post(
            "/chat/transaction",
            json={"message": "đổi giao dịch ăn xôi 50k ngày 27-11-2026 thành ăn phở 60k"},
            headers=headers,
        )
        assert r_edit.status_code == 200
        ed = r_edit.json()
        assert ed["status"] == "updated"
        assert ed["transaction"]["description"] == "ăn phở"
        assert ed["transaction"]["amount"] == -60000.0
        assert ed["transaction"]["category"] == "Food"

        # 4. Change category only
        r_cat = test_client.post(
            "/chat/transaction",
            json={"message": "đổi danh mục giao dịch ăn phở sang Mua sắm"},
            headers=headers,
        )
        assert r_cat.status_code == 200
        assert r_cat.json()["status"] == "updated"
        assert r_cat.json()["transaction"]["category"] == "Shopping"

        # 5. Specific delete: "xoá giao dịch ăn phở 60k ngày 27-11-2026"
        r_del = test_client.post(
            "/chat/transaction",
            json={"message": "xoá giao dịch ăn phở 60k ngày 27-11-2026"},
            headers=headers,
        )
        assert r_del.status_code == 200
        assert r_del.json()["status"] == "deleted"

        # Verify only the 30k transaction remains
        txns = test_client.get("/transactions", headers=headers).json()["transactions"]
        assert len(txns) == 1
        assert txns[0]["amount"] == -30000.0

    def test_chat_transaction_custom_and_updated_date(self, test_client):
        """Verify /chat/transaction supports natural Vietnamese dates and date-change commands."""
        import datetime
        import uuid
        from src.auth import create_access_token

        uid = f"chat-date-{uuid.uuid4().hex[:8]}"
        token = create_access_token({"sub": uid})
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Add transaction with explicit Vietnamese word date ("ngày 15 tháng 11 năm 2026")
        r_add = test_client.post(
            "/chat/transaction",
            json={"message": "ăn bún bò 45k ngày 15 tháng 11 năm 2026"},
            headers=headers,
        )
        assert r_add.status_code == 200
        assert r_add.json()["status"] == "saved"
        assert r_add.json()["transaction"]["date"] == "2026-11-15"

        # 2. Add transaction with relative Vietnamese date ("hôm kia")
        expected_hom_kia = (datetime.date.today() - datetime.timedelta(days=2)).isoformat()
        r_nat = test_client.post(
            "/chat/transaction",
            json={"message": "mua cà phê 35k hôm kia"},
            headers=headers,
        )
        assert r_nat.status_code == 200
        assert r_nat.json()["status"] == "saved"
        assert r_nat.json()["transaction"]["date"] == expected_hom_kia

        # 3. Natural-language date change command ("đổi ngày giao dịch ... thành ...")
        r_chg = test_client.post(
            "/chat/transaction",
            json={"message": "đổi ngày giao dịch ăn bún bò thành ngày 20 tháng 11 năm 2026"},
            headers=headers,
        )
        assert r_chg.status_code == 200
        assert r_chg.json()["status"] == "updated"
        assert r_chg.json()["transaction"]["date"] == "2026-11-20"
        assert r_chg.json()["transaction"]["description"] == "ăn bún bò"

        # 4. Natural-language relative date change command ("sửa thời gian ... sang hôm qua")
        expected_yesterday = (datetime.date.today() - datetime.timedelta(days=1)).isoformat()
        r_rel = test_client.post(
            "/chat/transaction",
            json={"message": "sửa thời gian giao dịch mua cà phê sang hôm qua"},
            headers=headers,
        )
        assert r_rel.status_code == 200
        assert r_rel.json()["status"] == "updated"
        assert r_rel.json()["transaction"]["date"] == expected_yesterday
        assert r_rel.json()["transaction"]["description"] == "mua cà phê"


