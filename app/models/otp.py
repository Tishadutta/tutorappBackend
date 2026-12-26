from datetime import datetime
from sqlalchemy import Column, Integer, String, DateTime, Index, UniqueConstraint
from app.db.database import Base


class OTPChallenge(Base):
    __tablename__ = "otp_challenges"
    __table_args__ = (UniqueConstraint("identifier", "role", name="uq_otp_challenge_identifier_role"),)

    id = Column(Integer, primary_key=True, index=True)
    identifier = Column(String(254), nullable=False, index=True)
    role = Column(String(10), nullable=False, index=True)
    code_hash = Column(String(64), nullable=False)
    attempts = Column(Integer, nullable=False, default=0)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    resend_after = Column(DateTime(timezone=True), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)
    invalidated_at = Column(DateTime(timezone=True), nullable=True)


class OTPRequestEvent(Base):
    __tablename__ = "otp_request_events"

    id = Column(Integer, primary_key=True, index=True)
    identifier_hash = Column(String(64), nullable=False, index=True)
    role = Column(String(10), nullable=False)
    request_ip = Column(String(64), nullable=True, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=datetime.utcnow)


Index("ix_otp_events_identifier_role_created", OTPRequestEvent.identifier_hash, OTPRequestEvent.role, OTPRequestEvent.created_at)
Index("ix_otp_events_ip_created", OTPRequestEvent.request_ip, OTPRequestEvent.created_at)
