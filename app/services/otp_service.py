import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

import httpx
from fastapi import HTTPException
from sqlalchemy import func, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.models import Student, Teacher
from app.models.otp import OTPChallenge, OTPRequestEvent
from app.utils.auth import create_access_token

OTP_TTL = timedelta(minutes=5)
RESEND_COOLDOWN = timedelta(seconds=60)
MAX_ATTEMPTS = 3
MAX_IDENTIFIER_REQUESTS_PER_HOUR = 5
MAX_IP_REQUESTS_PER_HOUR = 20


def _now():
    # Use timezone-aware UTC for the TIMESTAMPTZ OTP columns.
    return datetime.now(timezone.utc)


def _normalize_identifier(identifier: str) -> str:
    return identifier.strip().lower()


def _pepper() -> str:
    return settings.OTP_HASH_SECRET or settings.SECRET_KEY


def _identifier_digest(identifier: str, role: str) -> str:
    raw = f"{role}:{_normalize_identifier(identifier)}".encode()
    return hmac.new(_pepper().encode(), raw, hashlib.sha256).hexdigest()


def _otp_digest(identifier: str, role: str, otp: str) -> str:
    raw = f"{role}:{_normalize_identifier(identifier)}:{otp}".encode()
    return hmac.new(_pepper().encode(), raw, hashlib.sha256).hexdigest()


def _find_user(db: Session, identifier: str, role: str):
    model = Student if role == "student" else Teacher
    return db.query(model).filter(func.lower(model.email) == identifier).first()


def _send_email(identifier: str, role: str, otp: str):
    if not settings.RESEND_API_KEY or not settings.OTP_FROM_EMAIL:
        raise HTTPException(status_code=503, detail="Email OTP delivery is not configured")
    portal = "Student" if role == "student" else "Teacher"
    subject = f"{portal} Portal verification code"
    html = (
        f"<p>Your {portal} Portal login code is:</p>"
        f"<p style='font-size:28px;font-weight:700;letter-spacing:6px'>{otp}</p>"
        "<p>This code expires in 5 minutes. Do not share it with anyone.</p>"
    )
    try:
        response = httpx.post(
            "https://api.resend.com/emails",
            headers={"Authorization": f"Bearer {settings.RESEND_API_KEY}", "Content-Type": "application/json"},
            json={"from": settings.OTP_FROM_EMAIL, "to": [identifier], "subject": subject, "html": html},
            timeout=10.0,
        )
        response.raise_for_status()
    except httpx.HTTPError:
        raise HTTPException(status_code=502, detail="Unable to deliver the verification email. Please try again later.")


def send_otp(db: Session, identifier: str, role: str, request_ip: Optional[str]):
    identifier = _normalize_identifier(identifier)
    now = _now()
    id_hash = _identifier_digest(identifier, role)
    # Serialize first-time and resend requests for the same portal identity in PostgreSQL.
    db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"), {"lock_key": f"otp:{role}:{identifier}"})

    # Persistent, database-backed throttling works across multiple API workers.
    db.query(OTPRequestEvent).filter(OTPRequestEvent.created_at < now - timedelta(hours=24)).delete(synchronize_session=False)
    ip_count = 0
    if request_ip:
        ip_count = db.query(OTPRequestEvent).filter(
            OTPRequestEvent.request_ip == request_ip,
            OTPRequestEvent.created_at >= now - timedelta(hours=1)
        ).count()
    identifier_count = db.query(OTPRequestEvent).filter(
        OTPRequestEvent.identifier_hash == id_hash,
        OTPRequestEvent.role == role,
        OTPRequestEvent.created_at >= now - timedelta(hours=1)
    ).count()
    if ip_count >= MAX_IP_REQUESTS_PER_HOUR or identifier_count >= MAX_IDENTIFIER_REQUESTS_PER_HOUR:
        db.rollback()
        raise HTTPException(status_code=429, detail="Too many OTP requests. Please try again later.")

    # Enforce the cooldown from request events, including unknown accounts, so the
    # cooldown response does not reveal whether an address exists in the portal.
    last_event = db.query(OTPRequestEvent).filter(
        OTPRequestEvent.identifier_hash == id_hash,
        OTPRequestEvent.role == role,
        OTPRequestEvent.created_at >= now - RESEND_COOLDOWN,
    ).order_by(OTPRequestEvent.created_at.desc()).first()
    if last_event:
        remaining = max(1, int((RESEND_COOLDOWN - (now - last_event.created_at)).total_seconds()))
        db.rollback()
        raise HTTPException(status_code=429, detail=f"Please wait {remaining} seconds before requesting another code.")

    db.add(OTPRequestEvent(identifier_hash=id_hash, role=role, request_ip=request_ip, created_at=now))
    user = _find_user(db, identifier, role)
    challenge = db.query(OTPChallenge).filter(
        OTPChallenge.identifier == identifier,
        OTPChallenge.role == role,
    ).with_for_update().first()

    if challenge and challenge.resend_after > now:
        db.commit()  # retain rate-limit event
        seconds = max(1, int((challenge.resend_after - now).total_seconds()))
        raise HTTPException(status_code=429, detail=f"Please wait {seconds} seconds before requesting another code.")

    # Avoid revealing whether an address exists in either portal.
    if not user or (role == "teacher" and not user.is_verified):
        db.commit()
        return {"message": "If the account is eligible, a verification code will be sent."}

    otp = f"{secrets.randbelow(1_000_000):06d}"
    if challenge:
        challenge.code_hash = _otp_digest(identifier, role, otp)
        challenge.attempts = 0
        challenge.invalidated_at = None
        challenge.expires_at = now + OTP_TTL
        challenge.resend_after = now + RESEND_COOLDOWN
        challenge.created_at = now
    else:
        challenge = OTPChallenge(
            identifier=identifier, role=role,
            code_hash=_otp_digest(identifier, role, otp),
            attempts=0, expires_at=now + OTP_TTL,
            resend_after=now + RESEND_COOLDOWN, created_at=now
        )
        db.add(challenge)
    db.commit()

    try:
        _send_email(identifier, role, otp)
    except Exception:
        challenge.invalidated_at = _now()
        db.commit()
        raise

    return {"message": "If the account is eligible, a verification code will be sent.", "resend_after_seconds": 60}


def verify_otp(db: Session, identifier: str, role: str, otp: str):
    identifier = _normalize_identifier(identifier)
    now = _now()
    challenge = db.query(OTPChallenge).filter(
        OTPChallenge.identifier == identifier,
        OTPChallenge.role == role,
        OTPChallenge.invalidated_at.is_(None)
    ).order_by(OTPChallenge.id.desc()).with_for_update().first()

    if not challenge:
        raise HTTPException(status_code=400, detail="Invalid or expired verification code.")
    if challenge.expires_at <= now:
        challenge.invalidated_at = now
        db.commit()
        raise HTTPException(status_code=400, detail="Invalid or expired verification code.")
    if challenge.attempts >= MAX_ATTEMPTS:
        challenge.invalidated_at = now
        db.commit()
        raise HTTPException(status_code=429, detail="Maximum verification attempts exceeded. Request a new code.")

    expected = _otp_digest(identifier, role, otp)
    if not hmac.compare_digest(challenge.code_hash, expected):
        challenge.attempts += 1
        if challenge.attempts >= MAX_ATTEMPTS:
            challenge.invalidated_at = now
        db.commit()
        remaining = max(0, MAX_ATTEMPTS - challenge.attempts)
        raise HTTPException(status_code=400, detail=f"Invalid verification code. {remaining} attempts remaining.")

    user = _find_user(db, identifier, role)
    if not user or (role == "teacher" and not user.is_verified):
        challenge.invalidated_at = now
        db.commit()
        raise HTTPException(status_code=403, detail="This account is not eligible for portal access.")

    # Consume the OTP in the same transaction as the successful authentication.
    challenge.invalidated_at = now
    db.commit()

    token = create_access_token(
        data={"sub": str(user.id), "email": user.email},
        role=role
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "role": role,
        "user_id": user.id,
        "email": user.email,
    }
