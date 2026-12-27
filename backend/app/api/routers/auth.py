from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import limit_requests
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    generate_secure_token,
    hash_password,
    hash_token,
    verify_password,
)
from app.models.user import PasswordResetToken, RefreshToken, User, UserPreference
from app.schemas.auth import (
    ForgotPasswordRequest,
    ForgotPasswordResponse,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserOut,
    UserPreferencesOut,
    UserPreferencesUpdate,
    UserProfileUpdate,
)
from app.schemas.common import MessageResponse
from app.services.accounting import log_audit
from app.services.reports_service import export_transactions_csv

router = APIRouter(prefix="/auth", tags=["Authentication"])


def _issue_tokens(db: Session, user: User) -> TokenResponse:
    access = create_access_token(str(user.id))
    refresh, exp = create_refresh_token(str(user.id))
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=hash_token(refresh),
            expires_at=exp,
        )
    )
    db.commit()
    db.refresh(user)
    return TokenResponse(
        access_token=access,
        refresh_token=refresh,
        user=UserOut.model_validate(user),
    )


@router.post(
    "/register",
    response_model=TokenResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_requests("register", max_requests=20, window_seconds=60))],
)
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    existing = db.scalars(select(User).where(User.email == payload.email)).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="An account with this email already exists",
        )
    user = User(
        full_name=payload.full_name.strip(),
        email=payload.email,
        password_hash=hash_password(payload.password),
        preferred_currency=payload.preferred_currency.upper(),
        timezone=payload.timezone,
    )
    db.add(user)
    db.flush()
    db.add(UserPreference(user_id=user.id))
    log_audit(db, user.id, "user_registered", "user", str(user.id))
    return _issue_tokens(db, user)


@router.post(
    "/login",
    response_model=TokenResponse,
    dependencies=[Depends(limit_requests("login", max_requests=30, window_seconds=60))],
)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalars(select(User).where(User.email == payload.email)).first()
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is disabled")
    log_audit(db, user.id, "user_login", "user", str(user.id))
    return _issue_tokens(db, user)


@router.post("/refresh", response_model=TokenResponse)
def refresh_token(payload: RefreshRequest, db: Session = Depends(get_db)):
    try:
        decode_token(payload.refresh_token, expected_type="refresh")
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")

    t_hash = hash_token(payload.refresh_token)
    stored = db.scalars(select(RefreshToken).where(RefreshToken.token_hash == t_hash)).first()
    now = datetime.now(timezone.utc)
    if not stored or stored.revoked_at is not None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token revoked or invalid")
    exp = stored.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired")

    user = db.get(User, stored.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    stored.revoked_at = now
    return _issue_tokens(db, user)


@router.post("/logout", response_model=MessageResponse)
def logout(
    payload: LogoutRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.refresh_token:
        t_hash = hash_token(payload.refresh_token)
        stored = db.scalars(
            select(RefreshToken).where(
                RefreshToken.token_hash == t_hash,
                RefreshToken.user_id == user.id,
            )
        ).first()
        if stored:
            stored.revoked_at = datetime.now(timezone.utc)
            db.commit()
    return MessageResponse(message="Logged out successfully")


@router.post(
    "/forgot-password",
    response_model=ForgotPasswordResponse,
    dependencies=[Depends(limit_requests("forgot_pw", max_requests=10, window_seconds=60))],
)
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    email = str(payload.email).strip().lower()
    user = db.scalars(select(User).where(User.email == email)).first()
    raw_token = None
    if user:
        raw_token = generate_secure_token()
        expires = datetime.now(timezone.utc) + timedelta(minutes=settings.PASSWORD_RESET_EXPIRE_MINUTES)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=expires,
            )
        )
        log_audit(db, user.id, "password_reset_requested", "user", str(user.id))
        db.commit()

    # In production with SMTP configured, send email instead of returning token
    expose_dev_token = settings.APP_ENV.lower() in ("development", "dev", "test") and not settings.SMTP_HOST
    return ForgotPasswordResponse(
        message="If an account exists for that email, password reset instructions have been generated.",
        dev_reset_token=raw_token if expose_dev_token else None,
    )


@router.post("/reset-password", response_model=MessageResponse)
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    t_hash = hash_token(payload.token)
    record = db.scalars(select(PasswordResetToken).where(PasswordResetToken.token_hash == t_hash)).first()
    now = datetime.now(timezone.utc)
    if not record or record.used_at is not None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or already used reset token")
    exp = record.expires_at
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Reset token has expired")

    user = db.get(User, record.user_id)
    if not user:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Account not found")

    user.password_hash = hash_password(payload.new_password)
    record.used_at = now
    # Revoke active refresh tokens after password reset
    tokens = db.scalars(select(RefreshToken).where(RefreshToken.user_id == user.id, RefreshToken.revoked_at.is_(None))).all()
    for rt in tokens:
        rt.revoked_at = now
    log_audit(db, user.id, "password_reset_completed", "user", str(user.id))
    db.commit()
    return MessageResponse(message="Password has been reset successfully. Please sign in.")


@router.get("/me", response_model=UserOut)
def get_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not user.preferences:
        pref = UserPreference(user_id=user.id)
        db.add(pref)
        db.commit()
        db.refresh(user)
    return UserOut.model_validate(user)


@router.put("/me", response_model=UserOut)
def update_profile(
    payload: UserProfileUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    for field, value in payload.model_dump(exclude_unset=True).items():
        if field == "preferred_currency" and value:
            value = value.upper()
        setattr(user, field, value)
    log_audit(db, user.id, "profile_updated", "user", str(user.id))
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)


@router.put("/preferences", response_model=UserPreferencesOut)
def update_preferences(
    payload: UserPreferencesUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    pref = user.preferences
    if not pref:
        pref = UserPreference(user_id=user.id)
        db.add(pref)
        db.flush()
    if payload.sms_tracking_enabled is not None:
        pref.sms_tracking_enabled = payload.sms_tracking_enabled
    if payload.notification_preferences is not None:
        merged = dict(pref.notification_preferences or {})
        merged.update(payload.notification_preferences)
        pref.notification_preferences = merged
    if payload.daily_budget_settings is not None:
        merged = dict(pref.daily_budget_settings or {})
        merged.update(payload.daily_budget_settings)
        pref.daily_budget_settings = merged
    if payload.privacy_preferences is not None:
        merged = dict(pref.privacy_preferences or {})
        merged.update(payload.privacy_preferences)
        pref.privacy_preferences = merged
    log_audit(db, user.id, "preferences_updated", "user_preference", str(pref.id))
    db.commit()
    db.refresh(pref)
    return UserPreferencesOut.model_validate(pref)


@router.get("/export-data")
def export_my_data(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    csv_text = export_transactions_csv(db, user.id)
    return JSONResponse(
        content={
            "user": {
                "full_name": user.full_name,
                "email": user.email,
                "preferred_currency": user.preferred_currency,
                "timezone": user.timezone,
            },
            "transactions_csv": csv_text,
        }
    )


@router.delete("/account", response_model=MessageResponse)
def delete_my_account(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    db.delete(user)
    db.commit()
    return MessageResponse(message="Account and associated financial data permanently deleted.")
