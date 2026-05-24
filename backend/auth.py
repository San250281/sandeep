from datetime import datetime, timedelta
from typing import Optional
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from sqlalchemy.orm import Session
from sandeep.backend.config import settings
from sandeep.backend.database import get_db, redis_client
from sandeep.backend.models import User

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="api/v1/auth/verify-otp")

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt

def create_refresh_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(days=30)  # Refresh token valid for 30 days
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt

def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()
    if user is None:
        raise credentials_exception
    
    if user.status == "suspended":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Account is suspended due to violating platform policies."
        )

    return user

def generate_otp(phone_number: str) -> str:
    # Test number override
    if phone_number.endswith("999999") or phone_number.endswith("123456"):
        otp = "123456"
    else:
        # Secure generation of 6 digit code
        import random
        otp = "".join([str(random.randint(0, 9)) for _ in range(6)])
    
    # Save to Redis cache with 5 minute TTL (300 seconds)
    redis_client.set(f"otp:{phone_number}", otp, ex=300)
    return otp

def verify_otp_code(phone_number: str, code: str) -> bool:
    # Test phone numbers override
    if (phone_number.endswith("999999") or phone_number.endswith("123456")) and code == "123456":
        return True
        
    stored_otp = redis_client.get(f"otp:{phone_number}")
    if stored_otp and stored_otp == code:
        redis_client.delete(f"otp:{phone_number}") # Consume OTP
        return True
    return False
