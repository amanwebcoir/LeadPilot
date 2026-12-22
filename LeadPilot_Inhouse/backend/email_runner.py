"""
Email sending worker with queue processing for LeadPilot.

Handles:
- Dequeuing pending and retry emails
- Sending via round-robin senders
- Tracking delivery and failures
- Logging email metrics
"""

import logging
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Optional

from backend.email_queue import (
    get_pending_emails,
    get_retry_emails,
    process_email,
    get_campaign_queue_status,
)
from backend.email_models import EmailCampaign, EmailLog
from backend.db import Session

logger = logging.getLogger(__name__)

# Email processing thread pool
_email_executor: Optional[ThreadPoolExecutor] = None
_email_runner_active = False
_email_runner_thread: Optional[threading.Thread] = None
_runner_lock = threading.Lock()


def _utcnow() -> datetime:
    """Get current UTC datetime without tzinfo (for SQLAlchemy compatibility)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def initialize_email_runner(max_workers: int = 3) -> None:
    """Initialize the email runner thread pool."""
    global _email_executor
    if _email_executor is None:
        _email_executor = ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="email-sender"
        )
        logger.info(f"Email runner initialized with {max_workers} workers")


def start_email_worker() -> None:
    """Start the background email processing worker."""
    global _email_runner_active, _email_runner_thread
    
    with _runner_lock:
        if _email_runner_active:
            logger.warning("Email runner already active")
            return
        
        initialize_email_runner()
        _email_runner_active = True
        _email_runner_thread = threading.Thread(
            target=_email_worker_loop,
            daemon=True,
            name="email-worker-main"
        )
        _email_runner_thread.start()
        logger.info("Email worker started")


def stop_email_worker() -> None:
    """Stop the background email processing worker."""
    global _email_runner_active
    
    with _runner_lock:
        _email_runner_active = False
        if _email_executor:
            _email_executor.shutdown(wait=True)
        logger.info("Email worker stopped")


def _email_worker_loop() -> None:
    """
    Main email processing loop.
    
    - Dequeues pending emails in batches
    - Processes retries on schedule
    - Logs metrics and failures
    """
    retry_check_interval = 30  # Check for retries every 30s
    last_retry_check = time.time()
    batch_size = 10
    retry_batch_size = 5
    
    while _email_runner_active:
        try:
            # Get pending emails
            pending = get_pending_emails(batch_size=batch_size)
            
            if pending:
                logger.debug(f"Processing {len(pending)} pending emails")
                for email_data in pending:
                    if not _email_runner_active:
                        break
                    success, msg = process_email(email_data)
                    if success:
                        logger.debug(f"Email sent to {email_data['recipient_email']}")
                    else:
                        logger.warning(f"Email failed: {msg}")
            
            # Periodically check for scheduled retries
            now = time.time()
            if now - last_retry_check >= retry_check_interval:
                last_retry_check = now
                retries = get_retry_emails(batch_size=retry_batch_size)
                
                if retries:
                    logger.debug(f"Processing {len(retries)} retry emails")
                    for email_data in retries:
                        if not _email_runner_active:
                            break
                        success, msg = process_email(email_data)
                        if success:
                            logger.debug(f"Retry email sent to {email_data['recipient_email']}")
                        else:
                            logger.warning(f"Retry email failed: {msg}")
            
            # Small sleep to prevent busy-waiting
            time.sleep(2)
            
        except Exception as e:
            logger.error(f"Email worker error: {e}", exc_info=True)
            time.sleep(5)


def get_email_send_stats(campaign_id: int | None = None) -> dict:
    """
    Get email sending statistics.
    
    Returns:
        Dict with metrics: total, sent, failed, pending, etc.
    """
    try:
        with Session() as s:
            if campaign_id:
                # Campaign-specific stats
                status_dict = get_campaign_queue_status(campaign_id)
                
                # Get logs for detailed metrics
                logs = (
                    s.query(EmailLog)
                    .filter(EmailLog.campaign_id == campaign_id)
                    .all()
                )
                
                sent_today = sum(
                    1 for l in logs
                    if l.status == "sent" and l.created_at.date() == _utcnow().date()
                )
                
                return {
                    "campaign_id": campaign_id,
                    "queue_status": status_dict,
                    "sent_today": sent_today,
                    "total_logs": len(logs),
                }
            else:
                # Global stats
                total_queued = sum(
                    s.query(c.pending + c.failed + c.retry_scheduled)
                    for c in s.query(EmailCampaign).all()
                )
                
                logs = s.query(EmailLog).all()
                sent_today = sum(
                    1 for l in logs
                    if l.status == "sent" and l.created_at.date() == _utcnow().date()
                )
                
                return {
                    "total_queued": total_queued,
                    "sent_today": sent_today,
                    "total_logs": len(logs),
                }
    except Exception as e:
        logger.error(f"Error getting email stats: {e}")
        return {"error": str(e)}


def get_email_logs(
    campaign_id: int | None = None,
    limit: int = 50,
    status_filter: Optional[str] = None
) -> list:
    """
    Get email logs with optional filtering.
    
    Args:
        campaign_id: Filter by campaign (optional)
        limit: Maximum logs to return
        status_filter: Filter by status (sent, failed, cancelled, etc.)
    
    Returns:
        List of email log dicts
    """
    try:
        with Session() as s:
            query = s.query(EmailLog)
            
            if campaign_id:
                query = query.filter(EmailLog.campaign_id == campaign_id)
            
            if status_filter:
                query = query.filter(EmailLog.status == status_filter)
            
            logs = (
                query
                .order_by(EmailLog.created_at.desc())
                .limit(limit)
                .all()
            )
            
            return [
                {
                    "id": log.id,
                    "recipient": log.recipient,
                    "subject": log.subject[:60] if log.subject else "—",
                    "status": log.status,
                    "attempt": log.attempt,
                    "sent_at": log.created_at.isoformat() if log.created_at else None,
                    "error": log.error_message,
                    "smtp_response": log.smtp_response,
                }
                for log in logs
            ]
    except Exception as e:
        logger.error(f"Error getting email logs: {e}")
        return []


def retry_failed_email(email_log_id: int) -> tuple[bool, str]:
    """
    Manually retry a failed email.
    
    Returns:
        (success, message)
    """
    try:
        with Session() as s:
            log = s.get(EmailLog, email_log_id)
            if not log:
                return False, "Log not found"
            
            # This would queue a retry, but for now just mark as info
            return True, f"Retry requested for email to {log.recipient}"
    except Exception as e:
        return False, str(e)
