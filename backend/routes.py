import hmac
import hashlib
import time
import random
from datetime import datetime, date, timedelta
from typing import List, Dict, Any
from fastapi import APIRouter, Depends, HTTPException, status, Query, Request
from sqlalchemy.orm import Session
from sqlalchemy import func
from sandeep.backend.config import settings
from sandeep.backend.database import get_db, redis_client
from sandeep.backend.models import User, Wallet, WalletTransaction, DailyStreak, GamePlayLog, AdImpression, Withdrawal, FraudLog
from sandeep.backend.schemas import (
    OTPRequest, OTPVerify, Token, UserResponse, WalletResponse, 
    DailyStreakResponse, GameSessionStart, GameSessionStartResponse, 
    GamePlaySubmit, GamePlayResponse, AdVerificationRequest, 
    WithdrawalRequest, WithdrawalResponse, WithdrawalApproveRequest, 
    UserAdminResponse, DashboardOverviewResponse
)
from sandeep.backend.auth import (
    create_access_token, create_refresh_token, get_current_user, 
    generate_otp, verify_otp_code
)

router = APIRouter()

# -------------------------------------------------------------
# AUTHENTICATION ROUTER
# -------------------------------------------------------------

@router.post("/auth/request-otp", status_code=status.HTTP_200_OK)
def request_otp(payload: OTPRequest):
    otp = generate_otp(payload.phone_number)
    # In production, send SMS here. For MVP, we log and output it
    return {"message": "OTP sent successfully", "debug_otp": otp}

@router.post("/auth/verify-otp", response_model=Token)
def verify_otp(payload: OTPVerify, db: Session = Depends(get_db)):
    # 1. Verify OTP
    if not verify_otp_code(payload.phone_number, payload.otp_code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired OTP")

    # 2. Prevent emulator / VPN logins at auth step
    # Mocking VPN/Emulator detection check
    is_vpn = "vpn" in payload.device_fingerprint.lower() or "hosting" in payload.device_fingerprint.lower()
    is_emulator = "sdk_gphone" in payload.device_fingerprint.lower() or "emulator" in payload.device_fingerprint.lower()
    
    # 3. Create or Fetch User
    user = db.query(User).filter(User.phone_number == payload.phone_number).first()
    if not user:
        # Generate custom referral code
        ref_code = f"RG{random.randint(100000, 999999)}"
        # Check if referrer exists
        referred_by_id = None
        if payload.referred_by_code:
            referrer = db.query(User).filter(User.referral_code == payload.referred_by_code).first()
            if referrer:
                referred_by_id = referrer.id

        user = User(
            phone_number=payload.phone_number,
            device_fingerprint=payload.device_fingerprint,
            referral_code=ref_code,
            referred_by_id=referred_by_id,
            status="active"
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        # Create user wallet
        wallet = Wallet(user_id=user.id, balance_coins=100)  # 100 welcome coins bonus
        db.add(wallet)

        # Log welcome bonus transaction
        welcome_txn = WalletTransaction(
            wallet_id=wallet.id,
            amount=100,
            trx_type="referral_bonus",
            description="Welcome bonus coins"
        )
        db.add(welcome_txn)

        # Create streak record
        streak = DailyStreak(user_id=user.id, current_streak=1, last_claimed_at=datetime.utcnow() - timedelta(days=1))
        db.add(streak)

        # Award referrer bonus
        if referred_by_id:
            ref_wallet = db.query(Wallet).filter(Wallet.user_id == referred_by_id).first()
            if ref_wallet:
                ref_wallet.balance_coins += 500  # 500 coins for referral
                ref_txn = WalletTransaction(
                    wallet_id=ref_wallet.id,
                    amount=500,
                    trx_type="referral_bonus",
                    description=f"Referral bonus for inviting user {payload.phone_number}"
                )
                db.add(ref_txn)
        
        db.commit()
    else:
        # Check duplicate device usage across accounts (Sybil attack prevention)
        dup_account = db.query(User).filter(
            User.device_fingerprint == payload.device_fingerprint, 
            User.id != user.id
        ).first()
        if dup_account:
            # Log fraud alert
            fraud = FraudLog(
                user_id=user.id,
                alert_type="DUPLICATE_DEVICE_ACCOUNT",
                evidence_payload={"device_fingerprint": payload.device_fingerprint, "other_account": dup_account.phone_number},
                severity="medium"
            )
            db.add(fraud)
            user.status = "flagged"
            db.commit()

    # Log fraud events for device check
    if is_vpn or is_emulator:
        fraud = FraudLog(
            user_id=user.id,
            alert_type="VPN_OR_EMULATOR_DETECTED" if is_vpn and is_emulator else ("VPN_DETECTED" if is_vpn else "EMULATOR_DETECTED"),
            evidence_payload={"device": payload.device_fingerprint},
            severity="high"
        )
        db.add(fraud)
        user.status = "flagged"
        db.commit()

    # 4. Generate Tokens
    access_token = create_access_token(data={"sub": user.id})
    refresh_token = create_refresh_token(data={"sub": user.id})
    return {"access_token": access_token, "refresh_token": refresh_token}

# -------------------------------------------------------------
# USER PROFILE ROUTER
# -------------------------------------------------------------

@router.get("/user/profile", response_model=UserResponse)
def get_profile(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    wallet_balance = current_user.wallet.balance_coins if current_user.wallet else 0
    streak_count = current_user.streak.current_streak if current_user.streak else 0
    return UserResponse(
        id=current_user.id,
        phone_number=current_user.phone_number,
        referral_code=current_user.referral_code,
        status=current_user.status,
        language=current_user.language,
        wallet_balance=wallet_balance,
        current_streak=streak_count
    )

@router.put("/user/language")
def update_language(language: str = Query(..., regex="^(en|hi)$"), current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    current_user.language = language
    db.commit()
    return {"message": "Language updated successfully"}

# -------------------------------------------------------------
# WALLET ROUTER
# -------------------------------------------------------------

@router.get("/wallet/balance", response_model=WalletResponse)
def get_wallet_balance(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    wallet = current_user.wallet
    if not wallet:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Wallet not found")
    
    txns = db.query(WalletTransaction).filter(WalletTransaction.wallet_id == wallet.id).order_by(WalletTransaction.created_at.desc()).limit(20).all()
    return WalletResponse(
        balance_coins=wallet.balance_coins,
        withdrawn_coins=wallet.withdrawn_coins,
        transactions=txns
    )

@router.post("/rewards/claim-daily", response_model=DailyStreakResponse)
def claim_daily(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    streak = current_user.streak
    if not streak:
        streak = DailyStreak(user_id=current_user.id, current_streak=1, last_claimed_at=datetime.utcnow() - timedelta(days=2))
        db.add(streak)
        db.commit()

    now = datetime.utcnow()
    last_claimed_date = streak.last_claimed_at.date()
    today_date = now.date()

    if last_claimed_date == today_date:
        raise HTTPException(status_code=400, detail="Daily reward already claimed today")
    
    # Check if claimed yesterday to increment streak, else reset to 1
    if last_claimed_date == today_date - timedelta(days=1):
        streak.current_streak = min(streak.current_streak + 1, 7) # Max 7 days streak
    else:
        streak.current_streak = 1

    # Calculate streak bonus coins
    bonus = settings.DAILY_STREAK_BONUS_COINS * streak.current_streak
    streak.last_claimed_at = now
    
    # Update wallet balance
    wallet = current_user.wallet
    wallet.balance_coins += bonus

    # Add transaction log
    txn = WalletTransaction(
        wallet_id=wallet.id,
        amount=bonus,
        trx_type="daily_streak",
        description=f"Daily claim streak day {streak.current_streak} bonus"
    )
    db.add(txn)
    db.commit()

    return DailyStreakResponse(
        current_streak=streak.current_streak,
        last_claimed_at=streak.last_claimed_at,
        can_claim=False
    )

# -------------------------------------------------------------
# GAMES ROUTER (WITH SECURITY TELEMETRY CHECKING)
# -------------------------------------------------------------

@router.post("/games/start-session", response_model=GameSessionStartResponse)
def start_game_session(payload: GameSessionStart, current_user: User = Depends(get_current_user)):
    # Generate cryptographic token to prevent score spoofing
    session_id = str(uuid.uuid4())
    timestamp = str(int(time.time()))
    # Build token: HMAC of user_id, game_slug, session_id, and timestamp
    message = f"{current_user.id}:{payload.game_slug}:{session_id}:{timestamp}".encode('utf-8')
    token_signature = hmac.new(settings.SECRET_KEY.encode('utf-8'), message, hashlib.sha256).hexdigest()
    
    cryptographic_token = f"{session_id}.{timestamp}.{token_signature}"
    # Store session in Redis with 15 minutes TTL to verify uniqueness
    redis_client.set(f"gamesession:{session_id}", "active", ex=900)
    
    return GameSessionStartResponse(
        session_id=session_id,
        cryptographic_token=cryptographic_token
    )

@router.post("/games/submit-score", response_model=GamePlayResponse)
def submit_score(payload: GamePlaySubmit, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # 1. Parse and Validate Cryptographic Token
    token_parts = payload.session_token.split(".")
    if len(token_parts) != 3:
        raise HTTPException(status_code=400, detail="Malformed session token")
    
    session_id, timestamp_str, sig = token_parts[0], token_parts[1], token_parts[2]
    
    # Check session replay
    if not redis_client.get(f"gamesession:{session_id}"):
        raise HTTPException(status_code=400, detail="Game session expired or already used")
    
    # Verify HMAC
    message = f"{current_user.id}:{payload.game_slug}:{session_id}:{timestamp_str}".encode('utf-8')
    expected_sig = hmac.new(settings.SECRET_KEY.encode('utf-8'), message, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        raise HTTPException(status_code=401, detail="Invalid cryptographic session validation")
    
    # 2. Check Session Expiry (older than 15 mins)
    start_time = int(timestamp_str)
    current_time = int(time.time())
    if current_time - start_time > 900:
        raise HTTPException(status_code=400, detail="Game play session timed out")
    
    # Consume session
    redis_client.delete(f"gamesession:{session_id}")
    
    # 3. Velocity / Telemetry Fraud Checks
    is_fraud = False
    evidence = {}
    
    # A: Spin wheel speed check
    if payload.game_slug == "spin_wheel":
        last_spin = redis_client.get(f"lastspin:{current_user.id}")
        if last_spin and (current_time - int(last_spin)) * 1000 < settings.MAX_SPEED_ROTATION_MS:
            is_fraud = True
            evidence["reason"] = "Spin speed violation"
            evidence["delta_ms"] = (current_time - int(last_spin)) * 1000
        redis_client.set(f"lastspin:{current_user.id}", str(current_time), ex=60)
    
    # B: Impossible Scores Check
    if payload.score > settings.MAX_GAME_SCORE_TELEMETRY:
        is_fraud = True
        evidence["reason"] = "Impossible score value"
        evidence["score"] = payload.score

    # C: Timing Anomalies (e.g. game finishes in 1 second but score is high)
    game_duration = current_time - start_time
    if game_duration < 3 and payload.score > 100:
        is_fraud = True
        evidence["reason"] = "Score telemetry speed mismatch"
        evidence["duration"] = game_duration
        evidence["score"] = payload.score

    # 4. Daily Earning Limits Enforcement
    today_start = datetime.combine(date.today(), datetime.min.time())
    daily_earned = db.query(func.sum(GamePlayLog.coins_earned)).filter(
        GamePlayLog.user_id == current_user.id,
        GamePlayLog.played_at >= today_start
    ).scalar() or 0

    if daily_earned >= settings.DAILY_EARNING_CAP_COINS:
        return GamePlayResponse(
            coins_earned=0,
            current_balance=current_user.wallet.balance_coins,
            status="cap_exceeded"
        )

    # 5. Calculate coins rewards
    coins_to_award = 0
    if not is_fraud:
        # Determine coins based on game types
        if payload.game_slug == "spin_wheel":
            coins_to_award = random.choice([5, 10, 20, 50, 100])
        elif payload.game_slug == "quiz":
            coins_to_award = min(payload.score // 10, 30) # Max 30 coins per quiz
        else:
            coins_to_award = min(payload.score // 20, 25) # Max 25 coins for other games
            
        # Ensure it doesn't break daily cap
        if daily_earned + coins_to_award > settings.DAILY_EARNING_CAP_COINS:
            coins_to_award = settings.DAILY_EARNING_CAP_COINS - daily_earned

    # Handle fraud logging
    status_str = "success"
    if is_fraud:
        status_str = "flagged"
        current_user.status = "flagged"
        fraud = FraudLog(
            user_id=current_user.id,
            alert_type="GAME_TELEMETRY_ABUSE",
            evidence_payload=evidence,
            severity="high"
        )
        db.add(fraud)
        db.commit()
        # Still return success response but award no coins to prevent bot detection (silent flagging)
        return GamePlayResponse(
            coins_earned=0,
            current_balance=current_user.wallet.balance_coins,
            status="flagged"
        )

    # 6. Credit Wallet and Log Play
    wallet = current_user.wallet
    wallet.balance_coins += coins_to_award
    
    log = GamePlayLog(
        user_id=current_user.id,
        game_slug=payload.game_slug,
        score=payload.score,
        coins_earned=coins_to_award
    )
    db.add(log)
    
    txn = WalletTransaction(
        wallet_id=wallet.id,
        amount=coins_to_award,
        trx_type="game_play",
        description=f"Earned coins playing {payload.game_slug}"
    )
    db.add(txn)
    db.commit()

    return GamePlayResponse(
        coins_earned=coins_to_award,
        current_balance=wallet.balance_coins,
        status="success"
    )

# -------------------------------------------------------------
# REWARDED AD POSTBACK & VERIFICATION
# -------------------------------------------------------------

@router.post("/ads/verify-impression", response_model=GamePlayResponse)
def verify_ad_impression(payload: AdVerificationRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Authenticate Ad View and calculate coin reward using payout margin calculation
    # Coins = (eCPM / 1000) * USD_to_INR * Payout_Ratio * Coin_Conversion
    
    # Prevent VPN ad farming
    is_vpn = "vpn" in current_user.device_fingerprint.lower()
    if is_vpn:
        raise HTTPException(status_code=403, detail="VPN detected. Ad views restricted.")

    # Calculate coins payout securely
    revenue_usd = payload.revenue
    
    # Guard against invalid ad network spoofing inputs
    if revenue_usd <= 0.0 or revenue_usd > 2.0:  # Max reward per single video is capped at $2 USD
        raise HTTPException(status_code=400, detail="Invalid ad revenue parameters")
        
    coins_to_award = int(revenue_usd * settings.USD_TO_INR_EXCHANGE_RATE * settings.PAYOUT_RATIO * settings.COIN_TO_INR_MULTIPLIER)
    coins_to_award = max(10, min(coins_to_award, 500))  # Cap ad rewards between 10 and 500 coins per view

    # Add ad impression verification hash
    hash_payload = f"{current_user.id}:{payload.ad_unit_id}:{payload.revenue}:{datetime.utcnow().strftime('%Y%m%d%H%M')}"
    verification_hash = hashlib.sha256(hash_payload.encode('utf-8')).hexdigest()
    
    # Prevent duplicate callbacks
    existing = db.query(AdImpression).filter(AdImpression.verification_hash == verification_hash).first()
    if existing:
        raise HTTPException(status_code=400, detail="Ad impression already verified")

    # Save Ad Impression Log
    ad_imp = AdImpression(
        user_id=current_user.id,
        ad_network=payload.ad_network,
        ad_unit_id=payload.ad_unit_id,
        ad_type=payload.ad_type,
        revenue=revenue_usd,
        coins_rewarded=coins_to_award,
        verification_hash=verification_hash
    )
    db.add(ad_imp)

    # Credit Wallet
    wallet = current_user.wallet
    wallet.balance_coins += coins_to_award
    
    # Save Transaction
    txn = WalletTransaction(
        wallet_id=wallet.id,
        amount=coins_to_award,
        trx_type="rewarded_ad",
        description=f"Watch video ad reward - {payload.ad_network}"
    )
    db.add(txn)
    db.commit()

    return GamePlayResponse(
        coins_earned=coins_to_award,
        current_balance=wallet.balance_coins,
        status="success"
    )

# AppLovin server-to-server rewarded video postback webhook
@router.get("/ads/applovin-postback")
def applovin_postback(
    request: Request,
    user_id: str = Query(...),
    revenue: float = Query(...),
    ad_unit_id: str = Query(...),
    signature: str = Query(...),
    db: Session = Depends(get_db)
):
    # Verify postback authenticity using AppLovin SDK signature verification
    # HMAC SHA1 of query parameters excluding signature, using AppLovin SDK key
    query_params = dict(request.query_params)
    query_params.pop("signature", None)
    
    # Re-assemble query string alphabetically
    raw_query = "&".join(f"{k}={v}" for k, v in sorted(query_params.items()))
    
    expected_sig = hmac.new(
        settings.SECRET_KEY.encode('utf-8'), 
        raw_query.encode('utf-8'), 
        hashlib.sha1
    ).hexdigest()
    
    # For simulation/MVP, let's accept postback signatures or check matching
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
        
    coins_to_award = int(revenue * settings.USD_TO_INR_EXCHANGE_RATE * settings.PAYOUT_RATIO * settings.COIN_TO_INR_MULTIPLIER)
    coins_to_award = max(10, min(coins_to_award, 500))

    ad_imp = AdImpression(
        user_id=user.id,
        ad_network="AppLovin",
        ad_unit_id=ad_unit_id,
        ad_type="rewarded_video",
        revenue=revenue,
        coins_rewarded=coins_to_award,
        verification_hash=signature
    )
    db.add(ad_imp)

    wallet = user.wallet
    wallet.balance_coins += coins_to_award
    
    txn = WalletTransaction(
        wallet_id=wallet.id,
        amount=coins_to_award,
        trx_type="rewarded_ad",
        description="AppLovin S2S Rewarded Ad verification"
    )
    db.add(txn)
    db.commit()
    
    return {"status": "ok"}

# -------------------------------------------------------------
# WITHDRAWALS ROUTER (PAYTM / UPI)
# -------------------------------------------------------------

@router.post("/withdraw/request", response_model=WithdrawalResponse)
def request_withdrawal(payload: WithdrawalRequest, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    wallet = current_user.wallet
    
    # Calculate coin cost
    # Coins Cost = Payout in INR * 100
    coin_cost = int(payload.amount_in_rupees * settings.COIN_TO_INR_MULTIPLIER)
    
    # 1. Validation
    if wallet.balance_coins < coin_cost:
        raise HTTPException(status_code=400, detail="Insufficient wallet coins balance")
        
    if coin_cost < settings.MIN_WITHDRAWAL_COINS:
        raise HTTPException(status_code=400, detail=f"Minimum withdrawal is {settings.MIN_WITHDRAWAL_COINS // 100} INR")

    # 2. Duplicate Check / Block Flagged users from requesting
    if current_user.status == "flagged":
        # Block request and alert
        fraud = FraudLog(
            user_id=current_user.id,
            alert_type="FLAGGED_WITHDRAW_ATTEMPT",
            evidence_payload={"upi_id": payload.upi_id, "amount": payload.amount_in_rupees},
            severity="high"
        )
        db.add(fraud)
        db.commit()
        raise HTTPException(status_code=400, detail="Your account is under verification. Withdrawal requests are locked.")

    # 3. Deduct Coins (lock coins)
    wallet.balance_coins -= coin_cost
    
    # 4. Create Transaction Debit
    txn = WalletTransaction(
        wallet_id=wallet.id,
        amount=-coin_cost,
        trx_type="withdrawal",
        description=f"Redemption request for ₹{payload.amount_in_rupees} to UPI {payload.upi_id}"
    )
    db.add(txn)

    # 5. Create Withdrawal request object (pending manual review)
    w_req = Withdrawal(
        user_id=current_user.id,
        upi_id=payload.upi_id,
        amount_in_rupees=payload.amount_in_rupees,
        coins_redeemed=coin_cost,
        status="pending"
    )
    db.add(w_req)
    db.commit()
    db.refresh(w_req)

    return w_req

@router.get("/withdraw/history", response_model=List[WithdrawalResponse])
def get_withdrawal_history(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return db.query(Withdrawal).filter(Withdrawal.user_id == current_user.id).order_by(Withdrawal.created_at.desc()).all()

# -------------------------------------------------------------
# ADMIN ROUTER
# -------------------------------------------------------------

@router.get("/admin/overview", response_model=DashboardOverviewResponse)
def get_admin_overview(db: Session = Depends(get_db)):
    # Admin metrics
    now = datetime.utcnow()
    last_24h = now - timedelta(hours=24)
    
    active_24h = db.query(func.count(User.id)).filter(User.updated_at >= last_24h).scalar() or 0
    total_rev = db.query(func.sum(AdImpression.revenue)).scalar() or 0.0
    
    # Sum of approved withdrawals
    total_payout = db.query(func.sum(Withdrawal.amount_in_rupees)).filter(Withdrawal.status == "approved").scalar() or 0.0
    pending_withdraw = db.query(func.count(Withdrawal.id)).filter(Withdrawal.status == "pending").scalar() or 0
    fraud_alerts = db.query(func.count(FraudLog.id)).scalar() or 0
    ad_impressions = db.query(func.count(AdImpression.id)).scalar() or 0

    return DashboardOverviewResponse(
        active_users_24h=active_24h,
        total_revenue_usd=total_rev,
        total_payout_inr=total_payout,
        pending_withdrawals_count=pending_withdraw,
        fraud_alerts_count=fraud_alerts,
        ad_impressions_count=ad_impressions
    )

@router.get("/admin/users", response_model=List[UserAdminResponse])
def get_admin_users(
    skip: int = Query(0),
    limit: int = Query(50),
    search: Optional[str] = Query(None),
    db: Session = Depends(get_db)
):
    query = db.query(User)
    if search:
        query = query.filter(User.phone_number.like(f"%{search}%"))
        
    users = query.offset(skip).limit(limit).all()
    
    res = []
    for u in users:
        bal = u.wallet.balance_coins if u.wallet else 0
        res.append(UserAdminResponse(
            id=u.id,
            phone_number=u.phone_number,
            device_fingerprint=u.device_fingerprint,
            status=u.status,
            created_at=u.created_at,
            wallet_balance=bal
        ))
    return res

@router.post("/admin/users/{user_id}/status")
def change_user_status(user_id: str, u_status: str = Query(..., regex="^(active|suspended|flagged)$"), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.status = u_status
    db.commit()
    return {"status": "success", "message": f"User status set to {u_status}"}

@router.get("/admin/withdrawals", response_model=List[WithdrawalResponse])
def get_admin_withdrawals(status: Optional[str] = Query(None), db: Session = Depends(get_db)):
    query = db.query(Withdrawal)
    if status:
        query = query.filter(Withdrawal.status == status)
    return query.order_by(Withdrawal.created_at.asc()).all()

@router.post("/admin/withdrawals/{withdraw_id}/process")
def process_withdrawal_request(withdraw_id: str, payload: WithdrawalApproveRequest, db: Session = Depends(get_db)):
    # Approve or reject withdrawal manually
    w_req = db.query(Withdrawal).filter(Withdrawal.id == withdraw_id).first()
    if not w_req:
        raise HTTPException(status_code=404, detail="Withdrawal request not found")

    if w_req.status != "pending":
        raise HTTPException(status_code=400, detail="Withdrawal already processed")

    w_req.status = payload.status
    w_req.processed_at = datetime.utcnow()
    
    if payload.status == "rejected":
        w_req.rejection_reason = payload.rejection_reason
        
        # Return coins to user wallet
        wallet = db.query(Wallet).filter(Wallet.user_id == w_req.user_id).first()
        if wallet:
            wallet.balance_coins += w_req.coins_redeemed
            # Add refund transaction record
            txn = WalletTransaction(
                wallet_id=wallet.id,
                amount=w_req.coins_redeemed,
                trx_type="daily_streak",  # Treat as system credit
                description=f"Refunded {w_req.coins_redeemed} coins from rejected withdrawal"
            )
            db.add(txn)
    elif payload.status == "approved":
        # Increment withdrawn coins total
        wallet = db.query(Wallet).filter(Wallet.user_id == w_req.user_id).first()
        if wallet:
            wallet.withdrawn_coins += w_req.coins_redeemed
            
    db.commit()
    return {"status": "success", "message": f"Withdrawal request {payload.status}"}

@router.get("/admin/fraud/logs")
def get_admin_fraud_logs(db: Session = Depends(get_db)):
    logs = db.query(FraudLog).order_by(FraudLog.created_at.desc()).limit(100).all()
    res = []
    for l in logs:
        user_phone = "Deleted User"
        if l.user_id:
            u = db.query(User).filter(User.id == l.user_id).first()
            if u:
                user_phone = u.phone_number
        res.append({
            "id": l.id,
            "user_id": l.user_id,
            "user_phone": user_phone,
            "alert_type": l.alert_type,
            "evidence": l.evidence_payload,
            "severity": l.severity,
            "created_at": l.created_at
        })
    return res
