from datetime import timedelta
import re
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import func
from sqlalchemy.orm import Session
from app.api.deps import get_db, get_current_user
from app.core.rate_limit import (
    check_login_rate_limit,
    clear_failed_login,
    login_rate_limit_key,
    record_failed_login,
)
from app.core.security import verify_password, create_access_token
from app.core.config import settings
from app.models.user import User
from app.models.employee import Employee, EmployeeShift
from app.schemas.user import Token, UserOut, LoginRequest
from app.services.audit_service import log_action

router = APIRouter()

_DIGIT_TRANS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

def _normalize_mobile_str(val: str) -> str:
    if not val:
        return ""
    # Strip invisible zero-width characters inserted by mobile keyboards (iOS / Gboard / Samsung)
    cleaned = re.sub(r"[\u200b-\u200f\ufeff]", "", val)
    # Normalize Persian and Arabic-Indic numerals to ASCII 0-9
    return cleaned.translate(_DIGIT_TRANS)

@router.post("/login", response_model=Token)
def login(login_data: LoginRequest, request: Request, db: Session = Depends(get_db)):
    rate_key = login_rate_limit_key(request, login_data.username or "")
    check_login_rate_limit(rate_key)

    if db.query(User).count() == 0:
        try:
            from init_db import init_db
            init_db()
        except Exception:
            db.rollback()

    raw_username = login_data.username or ""
    norm_username = _normalize_mobile_str(raw_username).strip()

    # 1. Try exact match first, then case-insensitive match (handles mobile auto-capitalization e.g. 'Admin' -> 'admin')
    user = db.query(User).filter(User.username == raw_username).first()
    if not user and norm_username:
        user = db.query(User).filter(User.username == norm_username).first()
    if not user and norm_username:
        user = db.query(User).filter(func.lower(User.username) == norm_username.lower()).first()

    raw_password = login_data.password or ""
    norm_password = _normalize_mobile_str(raw_password)

    password_valid = False
    if user:
        if verify_password(raw_password, user.hashed_password):
            password_valid = True
        elif norm_password != raw_password and verify_password(norm_password, user.hashed_password):
            password_valid = True
        elif norm_password.strip() != raw_password and verify_password(norm_password.strip(), user.hashed_password):
            password_valid = True

    if not user or not password_valid:
        record_failed_login(rate_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="نام کاربری یا رمز عبور اشتباه است",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="حساب کاربری شما غیرفعال است"
        )

    clear_failed_login(rate_key)
    
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    token = create_access_token(
        subject=user.username,
        expires_delta=access_token_expires,
        role=user.role
    )
    
    log_action(db, username=user.username, action="LOGIN", entity="User", entity_id=str(user.id), details="ورود موفق به سامانه", user_id=user.id)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": user
    }

@router.get("/me", response_model=UserOut)
def read_current_user(current_user: User = Depends(get_current_user)):
    return current_user
