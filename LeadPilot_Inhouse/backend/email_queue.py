"""
Email queue workers with retry logic for LeadPilot.

Handles:
- Dequeuing pending emails
- Retrying failed emails with backoff
- Logging send attempts
- Updating campaign statistics
- Round-robin sender selection
"""

from datetime import datetime, timedelta, timezone
from typing import Tuple

from sqlalchemy import func, and_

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


def get_pending_emails(batch_size: int = 10) -> list:
    """
    Get next batch of pending emails to send.

    Returns:
        List of EmailQueue objects
    """
    with Session() as s:
        emails = (
            s.query(EmailQueue)
            .filter(EmailQueue.status == "pending")
            .order_by(EmailQueue.created_at.asc())
            .limit(batch_size)
            .all()
        )
        # Detach from session for safe processing
        return [
            {
                "id": e.id,
                "campaign_id": e.campaign_id,
                "lead_id": e.lead_id,
                "recipient_email": e.recipient_email,
                "subject": e.subject,
                "body": e.body,
                "attempt_count": e.attempt_count,
                "max_attempts": e.max_attempts,
            }
            for e in emails
        ]


def get_retry_emails(batch_size: int = 5) -> list:
    """
    Get emails scheduled for retry.

    Returns:
        List of EmailQueue objects ready for retry
    """
    with Session() as s:
        now = _utcnow()
        emails = (
            s.query(EmailQueue)
            .filter(
                EmailQueue.status == "retry_scheduled",
                EmailQueue.retry_at <= now,
            )
            .order_by(EmailQueue.retry_at.asc())
            .limit(batch_size)
            .all()
        )
        return [
            {
                "id": e.id,
                "campaign_id": e.campaign_id,
                "lead_id": e.lead_id,
                "recipient_email": e.recipient_email,
                "subject": e.subject,
                "body": e.body,
                "attempt_count": e.attempt_count,
                "max_attempts": e.max_attempts,
            }
            for e in emails
        ]


def is_suppressed(email: str) -> bool:
    """Check if email is on suppression list."""
    with Session() as s:
        return s.query(EmailSuppression).filter_by(email=email).first() is not None


def process_email(email_data: dict) -> Tuple[bool, str]:
    """
    Process a single email: select sender, send, log result.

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

    # Check suppression
    if is_suppressed(recipient_email):
        with Session() as s:
            queue = s.get(EmailQueue, email_id)
            if queue:
                queue.status = "cancelled"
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
        return False, f"No eligible senders: {err}"

    # Mark as processing
    with Session() as s:
        queue = s.get(EmailQueue, email_id)
        if not queue:
            return False, "Email queue item not found"
        queue.status = "processing"
        queue.sender_id = sender.id
        s.commit()

    # Send email
    success, response = send_email_via_sender(sender, recipient_email, subject, body)

    # Log attempt and update queue
    with Session() as s:
        queue = s.get(EmailQueue, email_id)
        if not queue:
            return False, "Email queue item not found"

        queue.attempt_count = attempt_count + 1

        log_entry = EmailLog(
            campaign_id=campaign_id,
            lead_id=lead_id,
            recipient=recipient_email,
            sender_id=sender.id,
            subject=subject,
            attempt=queue.attempt_count,
        )

        if success:
            queue.status = "sent"
            queue.sent_at = _utcnow()
            log_entry.status = "sent"
            log_entry.smtp_response = response

            # Update sender stats
            sender = s.get(EmailSender, sender.id)
            if sender:
                sender.total_sent += 1
                sender.last_sent_at = _utcnow()
                if sender.health_status != "healthy":
                    sender.health_status = "healthy"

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

            # Update sender failure count
            sender = s.get(EmailSender, sender.id)
            if sender:
                sender.total_failed += 1
                sender.last_test_error = response[:200]

            # Schedule retry or mark failed
            if queue.attempt_count < max_attempts:
                # Exponential backoff: 5min, 15min, 45min, 2h, 6h
                backoff_minutes = min(5 * (3 ** (queue.attempt_count - 1)), 360)
                queue.status = "retry_scheduled"
                queue.retry_at = _utcnow() + timedelta(minutes=backoff_minutes)
            else:
                queue.status = "failed"

                # Update sender health after repeated failures
                if sender and queue.attempt_count >= 3:
                    if sender.health_status == "healthy":
                        sender.health_status = "warning"
                    elif sender.health_status == "warning":
                        # Put on cooldown after multiple failures
                        mark_sender_cooldown(sender.id, minutes=30)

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
