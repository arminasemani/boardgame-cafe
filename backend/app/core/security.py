import hashlib
import hmac
from datetime import datetime, timedelta
from typing import Any, Union, Optional
from jose import jwt
from passlib.context import CryptContext
from app.core.config import settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

def _fallback_hash(password: str) -> str:
    # Deterministic SHA256-based fallback if bcrypt native library is missing in lightweight environments
    salt = settings.SECRET_KEY[:16].encode("utf-8")
    return "sha256$" + hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100000).hex()

def verify_password(plain_password: str, hashed_password: str) -> bool:
    if hashed_password.startswith("sha256$"):
        return hmac.compare_digest(_fallback_hash(plain_password), hashed_password)
    try:
        return pwd_context.verify(plain_password, hashed_password)
    except Exception:
        # Check against fallback
        return hmac.compare_digest(_fallback_hash(plain_password), hashed_password)

def get_password_hash(password: str) -> str:
    try:
        return pwd_context.hash(password)
    except Exception:
        return _fallback_hash(password)

def create_access_token(subject: Union[str, Any], expires_delta: Optional[timedelta] = None, role: Optional[str] = None) -> str:
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    
    to_encode = {
        "exp": expire,
        "sub": str(subject),
        "role": role or "staff"
    }
    encoded_jwt = jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return encoded_jwt

def decode_access_token(token: str) -> Optional[dict]:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        return payload
    except Exception:
        return None
