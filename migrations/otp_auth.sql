-- TutorConnect role-bound OTP authentication tables.
-- Run once against the same PostgreSQL database used by the FastAPI service.
CREATE TABLE IF NOT EXISTS otp_challenges (
    id BIGSERIAL PRIMARY KEY,
    identifier VARCHAR(254) NOT NULL,
    role VARCHAR(10) NOT NULL CHECK (role IN ('student', 'teacher')),
    code_hash VARCHAR(64) NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0 AND attempts <= 3),
    expires_at TIMESTAMPTZ NOT NULL,
    resend_after TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    invalidated_at TIMESTAMPTZ NULL,
    CONSTRAINT uq_otp_challenge_identifier_role UNIQUE (identifier, role)
);
CREATE INDEX IF NOT EXISTS ix_otp_challenges_identifier ON otp_challenges(identifier);
CREATE INDEX IF NOT EXISTS ix_otp_challenges_role ON otp_challenges(role);
CREATE INDEX IF NOT EXISTS ix_otp_challenges_expires_at ON otp_challenges(expires_at);
CREATE UNIQUE INDEX IF NOT EXISTS uq_otp_challenge_identifier_role
    ON otp_challenges(identifier, role);

CREATE TABLE IF NOT EXISTS otp_request_events (
    id BIGSERIAL PRIMARY KEY,
    identifier_hash VARCHAR(64) NOT NULL,
    role VARCHAR(10) NOT NULL CHECK (role IN ('student', 'teacher')),
    request_ip VARCHAR(64) NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_otp_request_events_identifier_hash ON otp_request_events(identifier_hash);
CREATE INDEX IF NOT EXISTS ix_otp_request_events_request_ip ON otp_request_events(request_ip);
CREATE INDEX IF NOT EXISTS ix_otp_events_identifier_role_created
    ON otp_request_events(identifier_hash, role, created_at);
CREATE INDEX IF NOT EXISTS ix_otp_events_ip_created
    ON otp_request_events(request_ip, created_at);
