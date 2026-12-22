"""
Email queue workers with retry logic for LeadPilot.

Handles:
- Dequeuing pending emails
- Retrying failed emails with backoff
- Logging send attempts
- Updating campaign statistics
- Round-robin sender selection
"""

import secrets
from datetime import datetime, timedelta, timezone
from typing import Tuple

from sqlalchemy import and_, func, or_, update

from backend.db import Session
from backend.email_models import (
    EmailQueue,
    EmailLog,
    EmailCampaign,
    EmailSender,
    EmailSuppression,
)
from backend.email_sender import get_next_eligible_sender, send_email_via_sender, mark_sender_cooldown
from backend.email_service import _utcnow

_PROCESSING_LOCK_TIMEOUT = timedelta(minutes=15)


def _claimable_filter(
    now: datetime,
    include_pending: bool,
    include_retries: bool,
    include_expired: bool,
):
    states = []
    if include_pending:
        states.append(EmailQueue.status == "pending")
    if include_retries:
        states.append(
            and_(
                EmailQueue.status == "retry_scheduled",
                EmailQueue.retry_at.is_not(None),
                EmailQueue.retry_at <= now,
            )
        )
    if include_expired:
        states.append(
            and_(
                EmailQueue.status == "processing",
                or_(
                    EmailQueue.claimed_at.is_(None),
                    EmailQueue.claimed_at <= now - _PROCESSING_LOCK_TIMEOUT,
                ),
            )
        )
    return or_(*states)


def _queue_payload(queue: EmailQueue, token: str, claimed_from_status: str) -> dict:
    return {
        "id": queue.id,
        "campaign_id": queue.campaign_id,
        "lead_id": queue.lead_id,
        "recipient_email": queue.recipient_email,
        "subject": queue.subject,
        "body": queue.body,
        "attempt_count": queue.attempt_count,
        "max_attempts": queue.max_attempts,
        "claim_token": token,
        "claimed_from_status": claimed_from_status,
    }


def _claim_batch(
    batch_size: int,
    include_pending: bool,
    include_retries: bool,
    include_expired: bool,
) -> list[dict]:
    now = _utcnow()
    claimable = _claimable_filter(now, include_pending, include_retries, include_expired)
    with Session() as s:
        candidates = (
            s.query(EmailQueue)
            .filter(claimable)
            .order_by(EmailQueue.created_at.asc(), EmailQueue.id.asc())
            .limit(batch_size)
            .all()
        )

    claimed = []
    for queue in candidates:
        token = secrets.token_urlsafe(32)
        claimed_from_status = "pending" if queue.status == "processing" else queue.status
        with Session() as s:
            result = s.execute(
                update(EmailQueue)
                .where(EmailQueue.id == queue.id, claimable)
                .values(
                    status="processing",
                    claimed_at=now,
                    claim_token=token,
                    sender_id=None,
                )
                .execution_options(synchronize_session=False)
            )
            if result.rowcount == 1:
                claimed.append(_queue_payload(queue, token, claimed_from_status))
            s.commit()
    return claimed


def _claim_one(email_id: int) -> tuple[str, str] | None:
    now = _utcnow()
    claimable = _claimable_filter(
        now,
        include_pending=True,
        include_retries=True,
        include_expired=True,
    )
    with Session() as s:
        current_status = s.query(EmailQueue.status).filter(EmailQueue.id == email_id).scalar()
        if current_status is None:
            return None
        s.commit()

        claimed_from_status = "pending" if current_status == "processing" else current_status
        token = secrets.token_urlsafe(32)
        result = s.execute(
            update(EmailQueue)
            .where(EmailQueue.id == email_id, claimable)
            .values(status="processing", claimed_at=now, claim_token=token, sender_id=None)
            .execution_options(synchronize_session=False)
        )
        if result.rowcount != 1:
            return None
        s.commit()
        return token, claimed_from_status


def _owns_claim(queue: EmailQueue | None, token: str) -> bool:
    return bool(queue and queue.status == "processing" and queue.claim_token == token)


def _release_claim(email_id: int, token: str, status: str) -> None:
    with Session() as s:
        queue = s.get(EmailQueue, email_id)
        if _owns_claim(queue, token):
            queue.status = status if status in ("pending", "retry_scheduled") else "pending"
            queue.claimed_at = None
            queue.claim_token = None
            queue.sender_id = None
            s.commit()


def _clear_claim(queue: EmailQueue) -> None:
    queue.claimed_at = None
    queue.claim_token = None


def get_pending_emails(batch_size: int = 10) -> list[dict]:
    """
    Get next batch of pending emails to send.

    Returns:
        List of EmailQueue objects
    """
    return _claim_batch(
        batch_size,
        include_pending=True,
        include_retries=False,
        include_expired=True,
    )


def get_retry_emails(batch_size: int = 5) -> list[dict]:
    """
    Get emails scheduled for retry.

    Returns:
        List of EmailQueue objects ready for retry
    """
    return _claim_batch(
        batch_size,
        include_pending=False,
        include_retries=True,
        include_expired=False,
    )


def is_suppressed(email: str) -> bool:
    """Check if email is on suppression list."""
    with Session() as s:
        return s.query(EmailSuppression).filter_by(email=email).first() is not None


def process_email(email_data: dict) -> Tuple[bool, str]:
    """
    Process a single email: select sender, send, log result.
    
    Distinguishes between:
    - Permanent failures (credential issues) - no retry
    - Temporary failures (network, rate limits) - retry with backoff

    Returns:
        (success, message)
    """
    email_id = email_data["id"]
    campaign_id = email_data["campaign_id"]
    lead_id = email_data["lead_id"]
    recipient_email = email_data["recipient_email"]
    subject = email_data["subject"]
    body = email_data["body"]
    attempt_count = email_data["attempt_count"]
    max_attempts = email_data["max_attempts"]
    claim_token = email_data.get("claim_token")
    claimed_from_status = email_data.get("claimed_from_status", "pending")

    if not claim_token:
        claim = _claim_one(email_id)
        if claim is None:
            return False, "Email queue item is already claimed or unavailable"
        claim_token, claimed_from_status = claim
    else:
        with Session() as s:
            if not _owns_claim(s.get(EmailQueue, email_id), claim_token):
                return False, "Email queue claim is no longer valid"

    # Check suppression
    if is_suppressed(recipient_email):
        with Session() as s:
            queue = s.get(EmailQueue, email_id)
            if _owns_claim(queue, claim_token):
                queue.status = "cancelled"
                queue.sender_id = None
                _clear_claim(queue)
                campaign = s.get(EmailCampaign, campaign_id)
                if campaign:
                    campaign.queued_count = max(0, campaign.queued_count - 1)
                s.add(
                    EmailLog(
                        campaign_id=campaign_id,
                        lead_id=lead_id,
                        recipient=recipient_email,
                        subject=subject,
                        status="cancelled",
                        attempt=attempt_count + 1,
                        error_message="Email on suppression list",
                    )
                )
                s.commit()
        return False, "Email on suppression list"

    # Select sender via round-robin
    sender, err = get_next_eligible_sender()
    if not sender:
        _release_claim(email_id, claim_token, claimed_from_status)
        return False, f"No eligible senders: {err}"
    sender_id = sender.id
    environment_sender = sender_id is None

    # Mark as processing
    with Session() as s:
        queue = s.get(EmailQueue, email_id)
        if not _owns_claim(queue, claim_token):
            return False, "Email queue claim is no longer valid"
        queue.sender_id = None if environment_sender else sender_id
        s.commit()

    # Send email
    success, response = send_email_via_sender(sender, recipient_email, subject, body)

    # Log attempt and update queue
    with Session() as s:
        queue = s.get(EmailQueue, email_id)
        if not _owns_claim(queue, claim_token):
            return False, "Email queue claim expired before the send result could be recorded"

        queue.attempt_count = attempt_count + 1
        _clear_claim(queue)

        log_entry = EmailLog(
            campaign_id=campaign_id,
            lead_id=lead_id,
            recipient=recipient_email,
            sender_id=None if environment_sender else sender_id,
            subject=subject,
            attempt=queue.attempt_count,
        )

        if success:
            queue.status = "sent"
            queue.sent_at = _utcnow()
            log_entry.status = "sent"
            log_entry.smtp_response = response

            # Update sender stats
            if not environment_sender:
                database_sender = s.get(EmailSender, sender_id)
                if database_sender:
                    database_sender.total_sent += 1
                    database_sender.last_sent_at = _utcnow()
                    if database_sender.health_status != "healthy":
                        database_sender.health_status = "healthy"

            # Update campaign
            campaign = s.get(EmailCampaign, campaign_id)
            if campaign:
                campaign.sent_count += 1
                campaign.queued_count = max(0, campaign.queued_count - 1)

            s.add(log_entry)
            s.commit()
            return True, "Email sent successfully"
        else:
            log_entry.status = "failed"
            log_entry.error_message = response[:500]

            # Check if this is a PERMANENT failure (credential issue)
            # Credential failures contain specific error keywords
            is_permanent_failure = any([
                "decryption failed" in response.lower(),
                "corrupted or unrecoverable" in response.lower(),
                "password decryption failed" in response.lower(),
                "invalid credentials" in response.lower(),
                "smtp authentication failed" in response.lower(),
            ])

            # Update sender failure count
            database_sender = None
            if not environment_sender:
                database_sender = s.get(EmailSender, sender_id)
                if database_sender:
                    database_sender.total_failed += 1
                    database_sender.last_test_error = response[:200]

            # Handle PERMANENT vs TEMPORARY failures differently
            if is_permanent_failure:
                # PERMANENT FAILURE: Don't retry, mark as permanently failed
                queue.status = "failed"
                log_entry.error_message = (
                    response[:500] + "\n[PERMANENT FAILURE - Credentials need reconfiguration]"
                )
                
                # Update campaign failed count
                campaign = s.get(EmailCampaign, campaign_id)
                if campaign:
                    campaign.failed_count += 1
                    campaign.queued_count = max(0, campaign.queued_count - 1)
                
                # Sender is already marked with health_status = "credentials_invalid"
                # by send_email_via_sender()
                
                s.add(log_entry)
                s.commit()
                
                return False, (
                    f"Permanent credential failure (attempt {queue.attempt_count}): {response[:100]}. "
                    "SMTP credentials must be reconfigured."
                )
            else:
                # TEMPORARY FAILURE: Retry with exponential backoff
                # Schedule retry or mark failed
                if queue.attempt_count < max_attempts:
                    # Exponential backoff: 5min, 15min, 45min, 2h, 6h
                    backoff_minutes = min(5 * (3 ** (queue.attempt_count - 1)), 360)
                    queue.status = "retry_scheduled"
                    queue.retry_at = _utcnow() + timedelta(minutes=backoff_minutes)
                else:
                    queue.status = "failed"

                    # Update sender health after repeated temporary failures
                    if database_sender and queue.attempt_count >= 3:
                        if database_sender.health_status == "healthy":
                            database_sender.health_status = "warning"
                        elif database_sender.health_status == "warning":
                            # Put on cooldown after multiple failures
                            mark_sender_cooldown(database_sender.id, minutes=30)

                    # Update campaign
                    campaign = s.get(EmailCampaign, campaign_id)
                    if campaign:
                        campaign.failed_count += 1
                        campaign.queued_count = max(0, campaign.queued_count - 1)

                s.add(log_entry)
                s.commit()
                return False, f"Failed (attempt {queue.attempt_count}/{max_attempts}): {response[:100]}"


def suppress_email(email: str, reason: str = "bounce") -> Tuple[bool, str]:
    """
    Add email to suppression list.

    Returns:
        (success, error message)
    """
    try:
        with Session() as s:
            # Check if already suppressed
            existing = s.query(EmailSuppression).filter_by(email=email).first()
            if existing:
                return True, "Already suppressed"

            suppression = EmailSuppression(email=email, reason=reason)
            s.add(suppression)
            s.commit()
            return True, ""
    except Exception as e:
        return False, str(e)


def get_campaign_queue_status(campaign_id: int) -> dict:
    """
    Get detailed queue status for a campaign.

    Returns:
        Dict with queue statistics
    """
    with Session() as s:
        total = (
            s.query(func.count(EmailQueue.id))
            .filter(EmailQueue.campaign_id == campaign_id)
            .scalar()
            or 0
        )
        pending = (
            s.query(func.count(EmailQueue.id))
            .filter(
                EmailQueue.campaign_id == campaign_id,
                EmailQueue.status == "pending",
            )
            .scalar()
            or 0
        )
        processing = (
            s.query(func.count(EmailQueue.id))
            .filter(
                EmailQueue.campaign_id == campaign_id,
                EmailQueue.status == "processing",
            )
            .scalar()
            or 0
        )
        sent = (
            s.query(func.count(EmailQueue.id))
            .filter(
                EmailQueue.campaign_id == campaign_id,
                EmailQueue.status == "sent",
            )
            .scalar()
            or 0
        )
        failed = (
            s.query(func.count(EmailQueue.id))
            .filter(
                EmailQueue.campaign_id == campaign_id,
                EmailQueue.status == "failed",
            )
            .scalar()
            or 0
        )
        retry_scheduled = (
            s.query(func.count(EmailQueue.id))
            .filter(
                EmailQueue.campaign_id == campaign_id,
                EmailQueue.status == "retry_scheduled",
            )
            .scalar()
            or 0
        )
        cancelled = (
            s.query(func.count(EmailQueue.id))
            .filter(
                EmailQueue.campaign_id == campaign_id,
                EmailQueue.status == "cancelled",
            )
            .scalar()
            or 0
        )

        return {
            "total": total,
            "pending": pending,
            "processing": processing,
            "sent": sent,
            "failed": failed,
            "retry_scheduled": retry_scheduled,
            "cancelled": cancelled,
        }
