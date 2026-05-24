import os
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    # App Settings
    APP_NAME: str = "Reward Gaming Platform"
    DEBUG: bool = True
    SECRET_KEY: str = os.getenv("SECRET_KEY", "SUPER_SECRET_HMAC_SIGNING_KEY_32_CHARS_MINIMUM_!!!!")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24 * 7  # 7 days token for mobile users

    # Database Settings
    DATABASE_URL: str = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/reward_gaming")

    # Redis Settings
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    # Coin Economy Configuration
    COIN_TO_INR_MULTIPLIER: int = 100  # 100 Coins = 1 INR
    MIN_WITHDRAWAL_COINS: int = 10000  # 10000 Coins = 100 INR (Minimum payout threshold)
    DAILY_EARNING_CAP_COINS: int = 2500  # Max 2500 coins earned per day to prevent velocity abuse
    DAILY_STREAK_BONUS_COINS: int = 100  # Base daily login bonus coins

    # Ad Payout Margin Settings (Dynamic calculations)
    PAYOUT_RATIO: float = 0.50  # 50% of ad revenue goes back to the user
    USD_TO_INR_EXCHANGE_RATE: float = 83.00  # Static conversion rate for MVP

    # Fraud Triggers
    MAX_SPEED_ROTATION_MS: int = 2000  # Minimum time between spin wheel spins (2s)
    MAX_GAME_SCORE_TELEMETRY: int = 10000  # Upper bound of acceptable scores

    class Config:
        env_file = ".env"

settings = Settings()
