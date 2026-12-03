"""Tests for Proactive Financial Advisor endpoints & calculations (KAN-43)."""
import uuid
from datetime import date, datetime, timezone
from fastapi.testclient import TestClient

from src.app import app
from src import advisor

client = TestClient(app)


def _get_auth_headers(username: str):
    client.post(
        "/register",
        json={
            "full_name": "Advisor Test User",
            "username": username,
            "password": "Password123!",
        },
    )
    login_resp = client.post(
        "/login",
        json={"username": username, "password": "Password123!"},
    )
    assert login_resp.status_code == 200, login_resp.text
    token = login_resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_coach_forecast_leaks_anomalies_and_cap_risks():
    username = f"user_adv_{uuid.uuid4().hex[:8]}"
    headers = _get_auth_headers(username)

    now = datetime.now(timezone.utc)
    cur_month = now.strftime("%Y-%m")
    prev_month = advisor._shift_month(cur_month, -1)

    # Seed previous month baseline
    for payload in [
        {"date": f"{prev_month}-01", "description": "Luong thang", "amount": 20000000.0, "category": "Income"},
        {"date": f"{prev_month}-05", "description": "Com trua", "amount": -100000.0, "category": "Food"},
        {"date": f"{prev_month}-10", "description": "Bun bo", "amount": -100000.0, "category": "Food"},
        {"date": f"{prev_month}-12", "description": "Mua ao", "amount": -2000000.0, "category": "Shopping"},
    ]:
        r = client.post("/transactions", headers=headers, json=payload)
        assert r.status_code == 201

    # Seed current month: recurring coffee leaks + large anomaly in Food
    day_str = f"{cur_month}-01"
    for payload in [
        {"date": day_str, "description": "Luong thang nay", "amount": 20000000.0, "category": "Income"},
        {"date": day_str, "description": "Highlands Coffee", "amount": -65000.0, "category": "Food"},
        {"date": day_str, "description": "Highlands Coffee", "amount": -65000.0, "category": "Food"},
        {"date": day_str, "description": "Highlands Coffee", "amount": -65000.0, "category": "Food"},
        {"date": day_str, "description": "Tiec nha hang lon", "amount": -1500000.0, "category": "Food"},
        {"date": day_str, "description": "Shopee order", "amount": -1200000.0, "category": "Shopping"},
    ]:
        r = client.post("/transactions", headers=headers, json=payload)
        assert r.status_code == 201

    # Set Food cap so it triggers exceeded or at_risk
    cap_resp = client.post("/caps", headers=headers, json={"category": "Food", "amount": 1500000.0})
    assert cap_resp.status_code == 200

    fc_resp = client.get("/coach/forecast", headers=headers)
    assert fc_resp.status_code == 200, fc_resp.text
    fc = fc_resp.json()

    assert fc["month"] == cur_month
    assert fc["current_income"] == 20000000.0
    assert fc["current_expense"] == 2895000.0
    assert fc["projected_expense"] >= fc["current_expense"]

    # Cap forecast for Food must be present and flagged
    food_cap = next((c for c in fc["cap_forecasts"] if c["category"] == "Food"), None)
    assert food_cap is not None
    assert food_cap["spent"] == 1695000.0
    assert food_cap["status"] == "exceeded"

    # Recurring leaks should detect Highlands Coffee (3 times)
    leaks = fc["recurring_leaks"]
    assert any("highlands" in l["normalized_key"] and l["count"] == 3 for l in leaks)

    # Anomaly should flag Tiec nha hang lon
    anomalies = fc["anomalies"]
    assert any("Tiec nha hang lon" in str(a["description"]) for a in anomalies)

    # Shopping should appear in uncapped top categories
    assert any(u["category"] == "Shopping" for u in fc["uncapped_top_categories"])


def test_coach_goals_crud_and_goal_plan():
    username = f"user_goal_{uuid.uuid4().hex[:8]}"
    headers = _get_auth_headers(username)

    now = datetime.now(timezone.utc)
    prev_month = advisor._shift_month(now.strftime("%Y-%m"), -1)
    client.post("/transactions", headers=headers, json={"date": f"{prev_month}-01", "description": "Salary", "amount": 15000000.0, "category": "Income"})
    client.post("/transactions", headers=headers, json={"date": f"{prev_month}-05", "description": "Shopee", "amount": -5000000.0, "category": "Shopping"})
    client.post("/transactions", headers=headers, json={"date": f"{prev_month}-10", "description": "Food", "amount": -4000000.0, "category": "Food"})
    client.post("/transactions", headers=headers, json={"date": f"{prev_month}-15", "description": "Cinema", "amount": -3000000.0, "category": "Entertainment"})

    # Goal needing 5M/month when baseline surplus is 3M/month -> achievable_with_cuts
    plan_resp = client.post(
        "/coach/goal-plan",
        headers=headers,
        json={"name": "Mua Laptop", "target_amount": 25000000, "target_months": 5},
    )
    assert plan_resp.status_code == 200, plan_resp.text
    plan = plan_resp.json()
    assert plan["monthly_required"] == 5000000.0
    assert plan["current_surplus"] == 3000000.0
    assert plan["monthly_gap"] == 2000000.0
    assert plan["feasibility"] in ("achievable_with_cuts", "stretch")
    assert len(plan["recommended_cuts"]) >= 1

    # Create & list & delete saved goal
    create_resp = client.post(
        "/coach/goals",
        headers=headers,
        json={"name": "Mua Laptop", "target_amount": 25000000, "target_months": 5},
    )
    assert create_resp.status_code == 201, create_resp.text
    goal = create_resp.json()["goal"]
    assert goal["monthly_required"] == 5000000.0

    list_resp = client.get("/coach/goals", headers=headers)
    assert list_resp.status_code == 200
    assert any(g["id"] == goal["id"] for g in list_resp.json()["goals"])

    del_resp = client.delete(f"/coach/goals/{goal['id']}", headers=headers)
    assert del_resp.status_code == 200


def test_coach_simulate_purchase_and_ai_coach_endpoint():
    username = f"user_sim_{uuid.uuid4().hex[:8]}"
    headers = _get_auth_headers(username)

    cur_month = datetime.now(timezone.utc).strftime("%Y-%m")
    client.post("/transactions", headers=headers, json={"date": f"{cur_month}-01", "description": "Salary", "amount": 20000000.0, "category": "Income"})
    client.post("/transactions", headers=headers, json={"date": f"{cur_month}-02", "description": "An uong", "amount": -1000000.0, "category": "Food"})
    client.post("/caps", headers=headers, json={"category": "Shopping", "amount": 2000000.0})

    # Simulate big shopping purchase that exceeds Shopping cap
    sim_resp = client.post(
        "/coach/simulate-purchase",
        headers=headers,
        json={"item_name": "Tai nghe Sony", "amount": 3500000, "category": "Shopping", "installments": 1},
    )
    assert sim_resp.status_code == 200, sim_resp.text
    sim = sim_resp.json()
    assert sim["cap_exceeded"] is True
    assert sim["cap_over_by"] == 1500000.0
    assert sim["verdict"] in ("caution", "delay")

    # Also check upgraded GET /coach returns valid structured insights & timestamp
    coach_resp = client.get("/coach", headers=headers)
    assert coach_resp.status_code == 200, coach_resp.text
    coach_data = coach_resp.json()
    assert isinstance(coach_data["insights"], list)
    assert len(coach_data["insights"]) >= 1
    assert "generated_at" in coach_data


def test_build_forecast_past_month_deterministic():
    """Past month forecast should equal actual total without projecting further days."""
    fake_store = type(
        "FakeStore",
        (),
        {
            "list_transactions": staticmethod(
                lambda uid, month=None: [
                    {"date": "2026-01-05", "description": "Salary", "amount": 10000000, "category": "Income"},
                    {"date": "2026-01-10", "description": "Lunch", "amount": -500000, "category": "Food"},
                ]
                if month == "2026-01"
                else []
            )
        },
    )()
    res = advisor.build_forecast(
        user_id="u1",
        userstore=fake_store,
        caps={"Food": 1000000},
        month="2026-01",
        today=date(2026, 11, 27),
    )
    assert res["is_current_month"] is False
    assert res["days_remaining"] == 0
    assert res["projected_expense"] == 500000.0
    assert res["projected_net"] == 9500000.0
