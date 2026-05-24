import uuid
from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime, ForeignKey, Enum, JSON, Numeric
from sqlalchemy.orm import relationship
from datetime import datetime
from sandeep.backend.database import Base

def generate_uuid():
    return str(uuid.uuid4())

class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    phone_number = Column(String(15), unique=True, nullable=False, index=True)
    device_fingerprint = Column(String(64), nullable=False, index=True)
    referral_code = Column(String(10), unique=True, nullable=False)
    referred_by_id = Column(String(36), ForeignKey("users.id"), nullable=True)
    status = Column(String(16), default="active")  # active, suspended, flagged
    language = Column(String(5), default="en")      # en, hi
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    wallet = relationship("Wallet", uselist=False, back_populates="user")
    streak = relationship("DailyStreak", uselist=False, back_populates="user")
    game_logs = relationship("GamePlayLog", back_populates="user")
    ad_logs = relationship("AdImpression", back_populates="user")
    withdrawals = relationship("Withdrawal", back_populates="user")
    referred_users = relationship("User", backref="referred_by", remote_side=[id])

class Wallet(Base):
    __tablename__ = "wallets"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    balance_coins = Column(Integer, default=0)
    withdrawn_coins = Column(Integer, default=0)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="wallet")
    transactions = relationship("WalletTransaction", back_populates="wallet", cascade="all, delete-orphan")

class WalletTransaction(Base):
    __tablename__ = "wallet_transactions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    wallet_id = Column(String(36), ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False)
    amount = Column(Integer, nullable=False)  # positive for credits, negative for debits
    trx_type = Column(String(32), nullable=False)  # game_play, rewarded_ad, offerwall_task, referral_bonus, daily_streak, withdrawal
    reference_id = Column(String(64), nullable=True)
    description = Column(String(255), nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    wallet = relationship("Wallet", back_populates="transactions")

class DailyStreak(Base):
    __tablename__ = "daily_streaks"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    current_streak = Column(Integer, default=1)
    last_claimed_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="streak")

class Game(Base):
    __tablename__ = "games"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    slug = Column(String(32), unique=True, nullable=False)  # quiz, spin_wheel, cricket_tap
    name = Column(String(64), nullable=False)
    coin_reward_per_play = Column(Integer, default=5)
    daily_play_limit = Column(Integer, default=10)
    is_active = Column(Boolean, default=True)

class GamePlayLog(Base):
    __tablename__ = "game_play_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    game_slug = Column(String(32), nullable=False)
    score = Column(Integer, nullable=False)
    coins_earned = Column(Integer, nullable=False)
    played_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="game_logs")

class AdImpression(Base):
    __tablename__ = "ad_impressions"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    ad_network = Column(String(32), nullable=False)  # AppLovin, AdMob, Unity
    ad_unit_id = Column(String(64), nullable=False)
    ad_type = Column(String(32), nullable=False)     # rewarded_video, interstitial
    revenue = Column(Float, nullable=False)          # ad revenue in USD
    coins_rewarded = Column(Integer, nullable=False)
    verification_hash = Column(String(64), unique=True, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="ad_logs")

class Withdrawal(Base):
    __tablename__ = "withdrawals"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    upi_id = Column(String(64), nullable=False)
    amount_in_rupees = Column(Float, nullable=False)
    coins_redeemed = Column(Integer, nullable=False)
    status = Column(String(16), default="pending")  # pending, approved, rejected, failed
    rejection_reason = Column(String(255), nullable=True)
    approved_by = Column(String(36), nullable=True)
    processed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

    # Relationships
    user = relationship("User", back_populates="withdrawals")

class FraudLog(Base):
    __tablename__ = "fraud_logs"

    id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    alert_type = Column(String(64), nullable=False)  # VPN_DETECTED, TELEMETRY_EXCEEDED, EMULATOR
    evidence_payload = Column(JSON, nullable=True)
    severity = Column(String(16), default="low")     # low, medium, high
    created_at = Column(DateTime, default=datetime.utcnow)
