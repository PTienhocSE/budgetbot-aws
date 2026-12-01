"""Tests for Vietnamese abbreviation expansion and personal correction memory (KAN-44)."""
import uuid
from fastapi.testclient import TestClient

from src.app import app
from src.nlp.preprocessor import expand_abbreviations, normalize_override_key, preprocess
from src.nlp.predictor import predict_transaction

client = TestClient(app)


def _get_auth_headers(username: str) -> dict:
    client.post(
        "/register",
        json={
            "full_name": "NLP Learning Test User",
            "username": username,
            "password": "Password123!",
        },
    )
    login_resp = client.post(
        "/login",
        json={"username": username, "password": "Password123!"},
    )
    assert login_resp.status_code == 200, login_resp.text
    return {"Authorization": f"Bearer {login_resp.json()['access_token']}"}


def test_vietnamese_abbreviation_expansion_and_cf_prediction():
    """Abbreviation 'cf' is expanded and 'uống cf hết 13k' classifies as Food with high confidence."""
    assert "cà phê" in expand_abbreviations("uống cf sáng")
    assert "trà sữa" in expand_abbreviations("mua ts")
    assert "cà_phê" in preprocess("uống cf") or "cà phê" in preprocess("uống cf")
    assert normalize_override_key("Uống CF 13k") == normalize_override_key("uong cf")

    for text in ("uống cf", "uống cf hết 13k", "cf sáng 25k"):
        res = predict_transaction(text, amount=-13000)
        assert res["category"] == "Food"
        assert res["confidence_level"] == "high"


def test_user_correction_memory_isolated_per_user():
    """Editing a transaction teaches user memory for that user only, and raises confidence to high."""
    user_a = _get_auth_headers(f"learn_a_{uuid.uuid4().hex[:8]}")
    user_b = _get_auth_headers(f"learn_b_{uuid.uuid4().hex[:8]}")

    unknown_desc = "Zyzzyx club fee"

    # 1. User A creates unknown transaction -> AI cannot reliably categorize as Health
    r1 = client.post(
        "/transactions",
        headers=user_a,
        json={"date": "2026-11-27", "description": unknown_desc, "amount": -120000},
    )
    assert r1.status_code == 201, r1.text
    txn_a = r1.json()["transaction"]
    assert txn_a["category"] != "Health"

    # 2. User A manually edits category to Health (even without sending confidence)
    upd = client.put(
        f"/transactions/{txn_a['id']}",
        headers=user_a,
        json={"category": "Health"},
    )
    assert upd.status_code == 200, upd.text
    updated_txn = upd.json()["transaction"]
    assert updated_txn["category"] == "Health"
    assert updated_txn["confidence"] == "high"
    assert updated_txn["engine"] == "user_confirmed"

    # 3. User A creates a similar transaction -> immediately hits user_memory
    r2 = client.post(
        "/transactions",
        headers=user_a,
        json={"date": "2026-11-28", "description": "zyzzyx club fee 50k", "amount": -50000},
    )
    assert r2.status_code == 201, r2.text
    txn_a2 = r2.json()["transaction"]
    assert txn_a2["category"] == "Health"
    assert txn_a2["confidence"] == "high"
    assert txn_a2["engine"] == "user_memory"

    # 4. User B is unaffected by User A's personal rule
    rb = client.post(
        "/transactions",
        headers=user_b,
        json={"date": "2026-11-28", "description": unknown_desc, "amount": -120000},
    )
    assert rb.status_code == 201, rb.text
    assert rb.json()["transaction"]["engine"] != "user_memory"

    # 5. User A can list and delete the learned override
    ov_list = client.get("/nlp/overrides", headers=user_a)
    assert ov_list.status_code == 200
    overrides = ov_list.json()["overrides"]
    assert len(overrides) == 1
    assert overrides[0]["category"] == "Health"

    del_resp = client.delete(f"/nlp/overrides/{overrides[0]['id']}", headers=user_a)
    assert del_resp.status_code == 200
    assert client.get("/nlp/overrides", headers=user_a).json()["overrides"] == []


def test_chat_edit_and_batch_review_teach_user_memory():
    """Both chat category edits and ReviewModal batch corrections update user memory."""
    headers = _get_auth_headers(f"learn_chat_{uuid.uuid4().hex[:8]}")

    # Chat add unknown phrase, then chat edit category
    add_res = client.post(
        "/chat/transaction",
        headers=headers,
        json={"message": "Quibbleplex membership 90k"},
    )
    assert add_res.status_code == 200, add_res.text
    assert add_res.json()["status"] == "saved"

    edit_res = client.post(
        "/chat/transaction",
        headers=headers,
        json={"message": "sửa danh mục giao dịch Quibbleplex membership thành Subscriptions"},
    )
    assert edit_res.status_code == 200, edit_res.text
    assert edit_res.json()["status"] == "updated"

    # Subsequent chat add with same description uses learned memory
    add_again = client.post(
        "/chat/transaction",
        headers=headers,
        json={"message": "Quibbleplex membership 95k"},
    )
    assert add_again.status_code == 200
    assert add_again.json()["transaction"]["category"] == "Subscriptions"
    assert add_again.json()["transaction"]["engine"] == "user_memory"

    # Batch review correction
    batch_res = client.post(
        "/transactions/batch",
        headers=headers,
        json={
            "transactions": [
                {
                    "date": "2026-11-28",
                    "description": "Snorlax daycare",
                    "amount": -200000,
                    "category": "Other",
                    "original_category": "Entertainment",
                    "confidence": "high",
                    "engine": "user_confirmed",
                }
            ]
        },
    )
    assert batch_res.status_code == 200
    follow_up = client.post(
        "/transactions",
        headers=headers,
        json={"date": "2026-11-28", "description": "Snorlax daycare", "amount": -200000},
    )
    assert follow_up.status_code == 201
    assert follow_up.json()["transaction"]["category"] == "Other"
    assert follow_up.json()["transaction"]["engine"] == "user_memory"
