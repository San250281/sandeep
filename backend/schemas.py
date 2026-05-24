from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime

# Auth Schemas
class OTPRequest(BaseModel):
    phone_number: str = Field(..., pattern=r"^\+?[1-9]\d{1,14}$", description="E.164 phone number format")

class OTPVerify(BaseModel):
    phone_number: str = Field(..., pattern=r"^\+?[1-9]\d{1,14}$")
    otp_code: str = Field(..., min_length=6, max_length=6)
    device_fingerprint: str
    referred_by_code: Optional[str] = None

class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"

class TokenData(BaseModel):
    user_id: Optional[str] = None

# Wallet & Streak Schemas
class TransactionResponse(BaseModel):
    id: str
    amount: int
    trx_type: str
    reference_id: Optional[str]
    description: Optional[str]
    created_at: datetime

    class Config:
        from_attributes = True

class WalletResponse(BaseModel):
    balance_coins: int
    withdrawn_coins: int
    transactions: List[TransactionResponse] = []

    class Config:
        from_attributes = True

class DailyStreakResponse(BaseModel):
    current_streak: int
    last_claimed_at: datetime
    can_claim: bool

# User Profile
class UserResponse(BaseModel):
    id: str
    phone_number: str
    referral_code: str
    status: str
    language: str
    wallet_balance: int
    current_streak: int

# Game Session & Telemetry Schemas
class GameSessionStart(BaseModel):
    game_slug: str

class GameSessionStartResponse(BaseModel):
    session_id: str
    cryptographic_token: str

class GamePlaySubmit(BaseModel):
    game_slug: str
    session_token: str
    score: int
    telemetry: Dict[str, Any]  # Captures timing, tap coordinates, speed to prevent bots

class GamePlayResponse(BaseModel):
    coins_earned: int
    current_balance: int
    status: str  # 'success' or 'flagged'

# Ad Impression Schemas
class AdVerificationRequest(BaseModel):
    ad_network: str  # AppLovin, AdMob, Unity
    ad_unit_id: str
    ad_type: str     # rewarded_video, interstitial
    revenue: float    # actual eCPM revenue in USD
    ad_telemetry: Dict[str, Any]

# Withdrawal Request Schemas
class WithdrawalRequest(BaseModel):
    upi_id: str = Field(..., pattern=r"^[\w\.\-_]{3,256}@\w{3,64}$", description="Valid Virtual Payment Address (VPA) / UPI ID")
    amount_in_rupees: float = Field(..., ge=100.0, le=10000.0)

class WithdrawalResponse(BaseModel):
    id: str
    upi_id: str
    amount_in_rupees: float
    coins_redeemed: int
    status: str
    created_at: datetime

    class Config:
        from_attributes = True

class WithdrawalApproveRequest(BaseModel):
    status: str  # 'approved' or 'rejected'
    rejection_reason: Optional[str] = None

# Admin Analytics Schemas
class UserAdminResponse(BaseModel):
    id: str
    phone_number: str
    device_fingerprint: str
    status: str
    created_at: datetime
    wallet_balance: int

class DashboardOverviewResponse(BaseModel):
    active_users_24h: int
    total_revenue_usd: float
    total_payout_inr: float
    pending_withdrawals_count: int
    fraud_alerts_count: int
    ad_impressions_count: int
