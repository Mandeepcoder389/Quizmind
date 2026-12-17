"""Email OTP generation, SMTP delivery, and verification helpers."""

from __future__ import annotations

import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

from flask import current_app, session

from app.extensions import db
from app.models.user import EmailOTP

OTP_COOLDOWN_SECONDS = 60
MAX_OTP_ATTEMPTS = 5
VERIFIED_GRACE_SECONDS = 15 * 60


class OTPRateLimitError(ValueError):
    """Raised when a user requests a new OTP before cooldown expires."""

    def __init__(self, message: str, retry_after: int) -> None:
        super().__init__(message)
        self.retry_after = retry_after


def ensure_otp_table() -> None:
    """Create the email_otps table if it does not exist yet."""
    EmailOTP.__table__.create(bind=db.engine, checkfirst=True)


def is_smtp_configured() -> bool:
    """Return True when SMTP sender email and password are configured."""
    return bool(
        (current_app.config.get("SMTP_EMAIL") or "").strip()
        and (current_app.config.get("SMTP_PASSWORD") or "").strip()
    )


def generate_otp_code() -> str:
    """Generate a cryptographically random 6-digit numeric OTP code."""
    return f"{secrets.randbelow(900000) + 100000}"


def send_otp_email(
    recipient_email: str,
    code: str,
    purpose: str,
    recipient_name: str | None = None,
) -> None:
    """Send a clean verification code email using the configured SMTP server."""
    smtp_email = (current_app.config.get("SMTP_EMAIL") or "").strip()
    smtp_password = (current_app.config.get("SMTP_PASSWORD") or "").strip()
    smtp_server = (current_app.config.get("SMTP_SERVER") or "smtp.gmail.com").strip()
    smtp_port = int(current_app.config.get("SMTP_PORT") or 587)
    expiry_minutes = int(current_app.config.get("OTP_EXPIRY_MINUTES") or 5)

    if not smtp_email or not smtp_password:
        raise RuntimeError("SMTP email credentials are not configured.")

    action_label = "Account Registration" if purpose == "register" else "Sign-In Verification"
    greeting = f"Hello {recipient_name}," if recipient_name else "Hello,"

    msg = EmailMessage()
    msg["Subject"] = f"QuizMind Verification Code: {code}"
    msg["From"] = f"QuizMind <{smtp_email}>"
    msg["To"] = recipient_email

    msg.set_content(
        f"{greeting}\n\n"
        f"Your QuizMind {action_label.lower()} code is: {code}\n\n"
        f"This code expires in {expiry_minutes} minutes. Do not share it with anyone.\n"
        "If you did not request this verification, you can safely ignore this email.\n"
    )

    msg.add_alternative(
        f"""
        <div style="font-family: 'Segoe UI', Arial, sans-serif; max-width: 520px; margin: 0 auto; padding: 24px; color: #0f172a; background: #ffffff; border: 1px solid #e2e8f0; border-radius: 10px;">
          <div style="font-size: 12px; font-weight: 700; letter-spacing: 1px; color: #3157d5; text-transform: uppercase;">QuizMind · {action_label}</div>
          <h2 style="margin: 10px 0 8px; font-size: 20px; color: #0f172a;">Verify your email address</h2>
          <p style="margin: 0 0 18px; font-size: 14px; line-height: 1.6; color: #475569;">{greeting} Enter the 6-digit code below to complete your {action_label.lower()}.</p>
          <div style="padding: 16px 20px; background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; text-align: center; margin-bottom: 18px;">
            <span style="font-family: 'Consolas', 'Courier New', monospace; font-size: 30px; font-weight: 700; letter-spacing: 8px; color: #0f172a;">{code}</span>
          </div>
          <p style="margin: 0 0 8px; font-size: 12.5px; color: #64748b;">This verification code is valid for <strong>{expiry_minutes} minutes</strong>.</p>
          <p style="margin: 0; font-size: 12px; color: #94a3b8;">If you did not initiate this request, you can ignore this message.</p>
        </div>
        """,
        subtype="html",
    )

    with smtplib.SMTP(smtp_server, smtp_port, timeout=15) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(smtp_email, smtp_password)
        server.send_message(msg)


def issue_email_otp(
    email: str,
    purpose: str,
    recipient_name: str | None = None,
) -> dict[str, int | str]:
    """Create, store, and email a new 6-digit OTP with resend rate limiting."""
    clean_email = email.strip().lower()
    if purpose not in {"register", "login"}:
        raise ValueError("Unsupported OTP verification purpose.")

    try:
        latest = (
            EmailOTP.query.filter_by(email=clean_email, purpose=purpose, is_verified=False)
            .order_by(EmailOTP.created_at.desc())
            .first()
        )
    except Exception:
        db.session.rollback()
        ensure_otp_table()
        latest = None

    now = datetime.now(timezone.utc)
    if latest is not None:
        created = (
            latest.created_at.replace(tzinfo=timezone.utc)
            if latest.created_at.tzinfo is None
            else latest.created_at
        )
        elapsed = (now - created).total_seconds()
        if elapsed < OTP_COOLDOWN_SECONDS:
            wait_sec = max(1, int(round(OTP_COOLDOWN_SECONDS - elapsed)))
            raise OTPRateLimitError(f"Please wait {wait_sec}s before requesting another code.", wait_sec)

    EmailOTP.query.filter_by(email=clean_email, purpose=purpose, is_verified=False).delete(
        synchronize_session=False
    )

    code = generate_otp_code()
    expiry_minutes = int(current_app.config.get("OTP_EXPIRY_MINUTES") or 5)
    otp = EmailOTP(
        email=clean_email,
        purpose=purpose,
        expires_at=now + timedelta(minutes=expiry_minutes),
    )
    otp.set_code(code)
    db.session.add(otp)
    db.session.flush()

    try:
        send_otp_email(clean_email, code, purpose, recipient_name=recipient_name)
    except Exception:
        db.session.rollback()
        raise

    db.session.commit()
    return {
        "expires_in": expiry_minutes * 60,
        "cooldown": OTP_COOLDOWN_SECONDS,
    }


def verify_email_otp(email: str, purpose: str, code: str) -> EmailOTP:
    """Validate a submitted 6-digit OTP code for an email and purpose."""
    clean_email = email.strip().lower()
    clean_code = (code or "").strip()
    if len(clean_code) != 6 or not clean_code.isdigit():
        raise ValueError("Enter the 6-digit numeric verification code.")

    try:
        otp = (
            EmailOTP.query.filter_by(email=clean_email, purpose=purpose, is_verified=False)
            .order_by(EmailOTP.created_at.desc())
            .first()
        )
    except Exception:
        db.session.rollback()
        ensure_otp_table()
        otp = None

    if otp is None:
        raise ValueError("No active verification code found. Click Verify email to send a new code.")

    now = datetime.now(timezone.utc)
    expires = (
        otp.expires_at.replace(tzinfo=timezone.utc)
        if otp.expires_at.tzinfo is None
        else otp.expires_at
    )
    if now > expires:
        raise ValueError("This verification code has expired. Request a new code.")

    if otp.attempts >= MAX_OTP_ATTEMPTS:
        raise ValueError("Too many incorrect attempts. Request a new verification code.")

    if not otp.check_code(clean_code):
        otp.attempts += 1
        db.session.commit()
        remaining = max(0, MAX_OTP_ATTEMPTS - otp.attempts)
        if remaining == 0:
            raise ValueError("Too many incorrect attempts. Request a new verification code.")
        raise ValueError(f"Invalid code. {remaining} attempt{'s' if remaining != 1 else ''} remaining.")

    otp.is_verified = True
    otp.verified_at = now
    db.session.commit()
    mark_session_email_verified(clean_email, purpose, otp.id)
    return otp


def _session_key(purpose: str) -> str:
    return f"email_otp_verified_{purpose}"


def mark_session_email_verified(email: str, purpose: str, otp_id: int) -> None:
    session[_session_key(purpose)] = {
        "email": email.strip().lower(),
        "otp_id": otp_id,
        "verified_at": datetime.now(timezone.utc).timestamp(),
    }


def is_session_email_verified(email: str, purpose: str) -> bool:
    record = session.get(_session_key(purpose))
    if not isinstance(record, dict):
        return False
    if record.get("email") != email.strip().lower():
        return False
    ts = float(record.get("verified_at") or 0)
    if datetime.now(timezone.utc).timestamp() - ts > VERIFIED_GRACE_SECONDS:
        session.pop(_session_key(purpose), None)
        return False
    return True


def clear_session_email_verified(purpose: str) -> None:
    session.pop(_session_key(purpose), None)
