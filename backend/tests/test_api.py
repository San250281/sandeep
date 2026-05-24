import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sandeep.backend.database import Base, get_db
from sandeep.backend.main import app
from sandeep.backend.models import User, Wallet, Game, DailyStreak

# Setup test database (in-memory SQLite)
SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"
engine = create_engine(SQLALCHEMY_DATABASE_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Override database dependency
def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_database():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    
    # Pre-populate some baseline records if needed
    db.commit()
    yield
    db.close()
    Base.metadata.drop_all(bind=engine)
    # Cleanup file database
    if os.path.exists("./test.db"):
        os.remove("./test.db")

def test_health_check():
    response = client.get("/health")
    assert response.statusCode == 200
    assert response.json()["status"] == "healthy"

def test_request_otp():
    response = client.post("/api/v1/auth/request-otp", json={"phone_number": "+919999912345"})
    assert response.statusCode == 200
    assert "debug_otp" in response.json()

def test_verify_otp_new_user():
    # Attempt mock login with test number suffix "123456"
    response = client.post("/api/v1/auth/verify-otp", json={
        "phone_number": "+919999912346",
        "otp_code": "123456",
        "device_fingerprint": "TestPhone_Fingerprint_1"
    })
    assert response.statusCode == 200
    json_data = response.json()
    assert "access_token" in json_data
    assert "refresh_token" in json_data
    assert json_data["token_type"] == "bearer"

def test_user_profile():
    # Login first
    login_res = client.post("/api/v1/auth/verify-otp", json={
        "phone_number": "+919999912346",
        "otp_code": "123456",
        "device_fingerprint": "TestPhone_Fingerprint_1"
    })
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Fetch Profile
    res = client.get("/api/v1/user/profile", headers=headers)
    assert res.statusCode == 200
    profile = res.json()
    assert profile["phone_number"] == "+919999912346"
    # Includes 100 welcome coins bonus
    assert profile["wallet_balance"] == 100

def test_claim_daily_streak():
    login_res = client.post("/api/v1/auth/verify-otp", json={
        "phone_number": "+919999912346",
        "otp_code": "123456",
        "device_fingerprint": "TestPhone_Fingerprint_1"
    })
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Claim daily bonus
    res = client.post("/api/v1/rewards/claim-daily", headers=headers)
    assert res.statusCode == 200
    data = res.json()
    assert data["current_streak"] == 1
    assert data["can_claim"] is False

    # Check updated wallet balance (100 welcome + 100 streak claim)
    profile_res = client.get("/api/v1/user/profile", headers=headers)
    assert profile_res.json()["wallet_balance"] == 200

def test_game_score_submission():
    login_res = client.post("/api/v1/auth/verify-otp", json={
        "phone_number": "+919999912346",
        "otp_code": "123456",
        "device_fingerprint": "TestPhone_Fingerprint_1"
    })
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Start Session
    session_res = client.post("/api/v1/games/start-session", json={"game_slug": "quiz"}, headers=headers)
    assert session_res.statusCode == 200
    sess_token = session_res.json()["cryptographic_token"]

    # Submit Score
    submit_res = client.post("/api/v1/games/submit-score", json={
        "game_slug": "quiz",
        "session_token": sess_token,
        "score": 150,
        "telemetry": {"clicks": 15, "average_time_per_click_ms": 1200}
    }, headers=headers)
    
    assert submit_res.statusCode == 200
    data = submit_res.json()
    assert data["status"] == "success"
    # Earned: score // 10 = 150 // 10 = 15 coins
    assert data["coins_earned"] == 15

def test_rewarded_ad_earning():
    login_res = client.post("/api/v1/auth/verify-otp", json={
        "phone_number": "+919999912346",
        "otp_code": "123456",
        "device_fingerprint": "TestPhone_Fingerprint_1"
    })
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Watch rewarded video
    ad_res = client.post("/api/v1/ads/verify-impression", json={
        "ad_network": "AppLovin",
        "ad_unit_id": "rev_video_01",
        "ad_type": "rewarded_video",
        "revenue": 0.024, # $0.024 ad revenue
        "ad_telemetry": {"watched_duration_sec": 30}
    }, headers=headers)

    assert ad_res.statusCode == 200
    data = ad_res.json()
    assert data["status"] == "success"
    # Coins = 0.024 * 83 * 0.50 * 100 = 99.6 -> 99 coins
    assert data["coins_earned"] == 99

def test_withdrawal_flow():
    login_res = client.post("/api/v1/auth/verify-otp", json={
        "phone_number": "+919999912346",
        "otp_code": "123456",
        "device_fingerprint": "TestPhone_Fingerprint_1"
    })
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Fail: Insufficient coins (we have 100 welcome coins, need 10000 coins for ₹100 withdrawal)
    fail_res = client.post("/api/v1/withdraw/request", json={
        "upi_id": "test@oksbi",
        "amount_in_rupees": 100.0
    }, headers=headers)
    assert fail_res.statusCode == 400

    # Let's mock credit the user's wallet with lots of coins to test success
    db = TestingSessionLocal()
    user = db.query(User).filter(User.phone_number == "+919999912346").first()
    user.wallet.balance_coins = 15000
    db.commit()
    db.close()

    # Success: Adequate balance
    success_res = client.post("/api/v1/withdraw/request", json={
        "upi_id": "sandeep@oksbi",
        "amount_in_rupees": 100.0
    }, headers=headers)
    assert success_res.statusCode == 200
    w_data = success_res.json()
    assert w_data["status"] == "pending"
    assert w_data["upi_id"] == "sandeep@oksbi"
    assert w_data["amount_in_rupees"] == 100.0
    
    # Verify manual withdrawal review approval by admin
    w_id = w_data["id"]
    admin_res = client.post(f"/api/v1/admin/withdrawals/{w_id}/process", json={
        "status": "approved"
    })
    assert admin_res.statusCode == 200
    assert admin_res.json()["status"] == "success"
