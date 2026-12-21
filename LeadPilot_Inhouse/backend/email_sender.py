"""
Smart Round-Robin sender selection with database persistence for LeadPilot.

Handles:
- Persistent round-robin rotation (survives restarts)
- Hourly and daily rate limit checks
- Health status and cooldown validation
- Priority-based fallback
- Thread-safe concurrent access
"""

import threading
from datetime import datetime, timedelta, timezone
from typing import Tuple

from sqlalchemy import func, and_

from backend.db import Session
from backend.email_models import EmailSender, SMTPRotationState, EmailLog
from backend.email_service import send_smtp_email
from backend.security import decrypt_key

_rr_lock = threading.Lock()


def _utcnow() -> datetime:
    """Get current UTC datetime without tzinfo (for SQLAlchemy compatibility)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_next_eligible_sender() -> Tuple[EmailSender | None, str]:
    """
    Select the next eligible sender using persistent round-robin.

    Respects:
    - enabled flag
    - production_active flag
    - health_status (must be healthy or unknown)
    - hourly_limit
    - daily_limit
    - cooldown periods

    Returns:
        (sender_object or None, error_message)
    """
    with _rr_lock:
        with Session() as s:
            # Get or create rotation state
            rotation = s.query(SMTPRotationState).filter_by(name="default").first()
            if not rotation:
                rotation = SMTPRotationState(name="default", last_sender_id=None)
                s.add(rotation)
                s.commit()

            last_id = rotation.last_sender_id or 0
            now = _utcnow()

            # Get all eligible senders (enabled, production, healthy)
            eligible = (
                s.query(EmailSender)
                .filter(
                    EmailSender.enabled == True,
                    EmailSender.production_active == True,
                    EmailSender.health_status.in_(["healthy", "unknown"]),
                )
                .order_by(EmailSender.priority.asc(), EmailSender.id.asc())
                .all()
            )

            if not eligible:
                return None, "No eligible senders configured"

            # Find next sender after last_id
            next_sender = None
            for sender in eligible:
                if sender.id > last_id:
                    next_sender = sender
                    break

            # Wrap around if no sender found after last_id
            if not next_sender:
                next_sender = eligible[0]

            # Check hourly and daily limits
            today = now.date()
            hour_ago = now - timedelta(hours=1)

            hourly_sent = (
                s.query(func.count(EmailLog.id))
                .filter(
                    EmailLog.sender_id == next_sender.id,
                    EmailLog.created_at >= hour_ago,
                    EmailLog.status == "sent",
                )
                .scalar()
                or 0
            )

            daily_sent = (
                s.query(func.count(EmailLog.id))
                .filter(
                    EmailLog.sender_id == next_sender.id,
                    func.date(EmailLog.created_at) == today,
                    EmailLog.status == "sent",
                )
                .scalar()
                or 0
            )

            if hourly_sent >= next_sender.hourly_limit:
                return None, f"Sender {next_sender.sender_email} hourly limit reached ({hourly_sent}/{next_sender.hourly_limit})"

            if daily_sent >= next_sender.daily_limit:
                return None, f"Sender {next_sender.sender_email} daily limit reached ({daily_sent}/{next_sender.daily_limit})"

            # Check cooldown
            if next_sender.cooldown_until and now < next_sender.cooldown_until:
                remaining = (next_sender.cooldown_until - now).total_seconds()
                return None, f"Sender {next_sender.sender_email} in cooldown for {remaining:.0f}s"

            # Update rotation pointer
            rotation.last_sender_id = next_sender.id
            rotation.updated_at = now
            s.commit()

            return next_sender, ""


def send_email_via_sender(
    sender: EmailSender,
    recipient: str,
    subject: str,
    body: str,
) -> Tuple[bool, str]:
    """
    Send email via specific sender.

    Returns:
        (success, response_or_error)
    """
    try:
        plain_pwd = decrypt_key(sender.encrypted_password)
        if not plain_pwd:
            return False, "Failed to decrypt sender password"

        success, response = send_smtp_email(
            smtp_host=sender.smtp_host,
            smtp_port=sender.smtp_port,
            encryption_type=sender.encryption_type,
            username=sender.username,
            password=plain_pwd,
            sender_email=sender.sender_email,
            sender_name=sender.sender_name,
            recipient=recipient,
            subject=subject,
            body=body,
        )

        return success, response
    except Exception as e:
        return False, str(e)


def mark_sender_cooldown(sender_id: int, minutes: int = 15) -> Tuple[bool, str]:
    """
    Put a sender on cooldown (after repeated failures).

    Returns:
        (success, error_message)
    """
    try:
        with Session() as s:
            sender = s.get(EmailSender, sender_id)
            if not sender:
                return False, "Sender not found"

            now = _utcnow()
            sender.cooldown_until = now + timedelta(minutes=minutes)
            sender.health_status = "warning"
            s.commit()
            return True, ""
    except Exception as e:
        return False, str(e)


def reset_sender_cooldown(sender_id: int) -> Tuple[bool, str]:
    """
    Clear cooldown and restore sender to healthy status.

    Returns:
        (success, error_message)
    """
    try:
        with Session() as s:
            sender = s.get(EmailSender, sender_id)
            if not sender:
                return False, "Sender not found"

            sender.cooldown_until = None
            sender.health_status = "healthy"
            s.commit()
            return True, ""
    except Exception as e:
        return False, str(e)
