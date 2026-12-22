"""
Email campaign management for LeadPilot.

Handles:
- Campaign creation and configuration
- Campaign status transitions
- Lead-to-queue population
- Campaign statistics and tracking
"""

from datetime import datetime, timezone
from typing import Tuple, List

from sqlalchemy import func

from backend.db import Session, Lead
from backend.email_models import EmailCampaign, EmailQueue, EmailLog

def _utcnow() -> datetime:
    """Get current UTC datetime without tzinfo (for SQLAlchemy compatibility)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


def create_campaign(
    name: str,
    subject: str,
    body: str,
) -> Tuple[EmailCampaign | None, str]:
    """
    Create a new email campaign in draft status.

    Returns:
        (campaign object or None, error message)
    """
    try:
        name = name.strip()
        if not name:
            return None, "Campaign name cannot be empty"

        with Session() as s:
            # Check for duplicate name
            existing = s.query(EmailCampaign).filter_by(name=name).first()
            if existing:
                return None, f"Campaign '{name}' already exists"

            campaign = EmailCampaign(
                name=name,
                subject=subject.strip(),
                body=body.strip(),
                status="draft",
            )

            s.add(campaign)
            s.commit()
            return campaign, ""
    except Exception as e:
        return None, str(e)


def schedule_campaign(
    campaign_id: int,
    lead_ids: List[int],
) -> Tuple[bool, str]:
    """
    Schedule a campaign by populating the email queue with leads.

    Transitions campaign from draft -> scheduled.

    Returns:
        (success, error_message)
    """
    try:
        with Session() as s:
            campaign = s.get(EmailCampaign, campaign_id)
            if not campaign:
                return False, "Campaign not found"

            if campaign.status != "draft":
                return False, f"Campaign must be in draft status, not {campaign.status}"

            if not lead_ids:
                return False, "No leads selected"

            # De-duplicate submitted IDs so an input list cannot queue the same lead twice.
            requested_ids = list(dict.fromkeys(lead_ids))
            leads = s.query(Lead).filter(Lead.id.in_(requested_ids)).all()
            if not leads:
                return False, "No valid leads found"

            # Create queue entries
            queued_count = 0
            no_email_count = 0
            for lead in leads:
                if not lead.email:
                    no_email_count += 1
                    continue  # Skip leads without email

                queue_item = EmailQueue(
                    campaign_id=campaign_id,
                    lead_id=lead.id,
                    recipient_email=lead.email,
                    subject=campaign.subject,
                    body=campaign.body,
                    status="pending",
                )
                s.add(queue_item)
                queued_count += 1

            # Update campaign
            campaign.total_leads = len(requested_ids)
            campaign.queued_count = queued_count
            campaign.no_email_count = no_email_count
            campaign.skipped_count = len(requested_ids) - len(leads)
            campaign.status = "scheduled"
            campaign.started_at = _utcnow()

            s.commit()
            return True, ""
    except Exception as e:
        return False, str(e)


def start_campaign(campaign_id: int) -> Tuple[bool, str]:
    """
    Transition campaign from scheduled -> running.

    Returns:
        (success, error_message)
    """
    try:
        with Session() as s:
            campaign = s.get(EmailCampaign, campaign_id)
            if not campaign:
                return False, "Campaign not found"

            if campaign.status == "scheduled":
                campaign.status = "running"
                s.commit()
                return True, ""
            elif campaign.status == "running":
                return True, "Campaign already running"
            else:
                return False, f"Cannot start campaign in {campaign.status} status"
    except Exception as e:
        return False, str(e)


def pause_campaign(campaign_id: int) -> Tuple[bool, str]:
    """
    Pause campaign (running -> paused).

    Returns:
        (success, error_message)
    """
    try:
        with Session() as s:
            campaign = s.get(EmailCampaign, campaign_id)
            if not campaign:
                return False, "Campaign not found"

            if campaign.status == "running":
                campaign.status = "paused"
                s.commit()
                return True, ""
            else:
                return False, f"Cannot pause campaign in {campaign.status} status"
    except Exception as e:
        return False, str(e)


def resume_campaign(campaign_id: int) -> Tuple[bool, str]:
    """
    Resume campaign (paused -> running).

    Returns:
        (success, error_message)
    """
    try:
        with Session() as s:
            campaign = s.get(EmailCampaign, campaign_id)
            if not campaign:
                return False, "Campaign not found"

            if campaign.status == "paused":
                campaign.status = "running"
                s.commit()
                return True, ""
            else:
                return False, f"Cannot resume campaign in {campaign.status} status"
    except Exception as e:
        return False, str(e)


def stop_campaign(campaign_id: int) -> Tuple[bool, str]:
    """
    Stop campaign immediately (any status -> stopped).

    Returns:
        (success, error_message)
    """
    try:
        with Session() as s:
            campaign = s.get(EmailCampaign, campaign_id)
            if not campaign:
                return False, "Campaign not found"

            if campaign.status == "stopped":
                return True, "Campaign already stopped"

            campaign.status = "stopped"
            campaign.finished_at = _utcnow()

            # Mark all pending/processing items as cancelled
            cancelled_count = s.query(EmailQueue).filter(
                EmailQueue.campaign_id == campaign_id,
                EmailQueue.status.in_(["pending", "processing", "retry_scheduled"]),
            ).update(
                {
                    "status": "cancelled",
                    "claimed_at": None,
                    "claim_token": None,
                    "sender_id": None,
                },
                synchronize_session=False,
            )
            campaign.queued_count = max(0, campaign.queued_count - cancelled_count)

            s.commit()
            return True, ""
    except Exception as e:
        return False, str(e)


def get_campaign_stats(campaign_id: int) -> dict:
    """
    Get campaign statistics.

    Returns:
        Dict with sent, failed, pending, etc.
    """
    with Session() as s:
        campaign = s.get(EmailCampaign, campaign_id)
        if not campaign:
            return {}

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
        retry_scheduled = (
            s.query(func.count(EmailQueue.id))
            .filter(
                EmailQueue.campaign_id == campaign_id,
                EmailQueue.status == "retry_scheduled",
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
            "id": campaign.id,
            "name": campaign.name,
            "status": campaign.status,
            "total_leads": campaign.total_leads,
            "queued": pending + processing + retry_scheduled,
            "skipped": campaign.skipped_count,
            "without_email": campaign.no_email_count,
            "sent": sent,
            "failed": failed,
            "pending": pending,
            "processing": processing,
            "retry_scheduled": retry_scheduled,
            "cancelled": cancelled,
            "created_at": campaign.created_at.isoformat() if campaign.created_at else None,
            "started_at": campaign.started_at.isoformat() if campaign.started_at else None,
            "finished_at": campaign.finished_at.isoformat() if campaign.finished_at else None,
        }


def list_campaigns(limit: int = 50, offset: int = 0) -> Tuple[List[dict], int]:
    """
    List campaigns with statistics.

    Returns:
        (list of campaign dicts, total count)
    """
    with Session() as s:
        total = s.query(EmailCampaign).count()
        campaigns = (
            s.query(EmailCampaign)
            .order_by(EmailCampaign.id.desc())
            .limit(limit)
            .offset(offset)
            .all()
        )

        result = []
        for campaign in campaigns:
            stats = get_campaign_stats(campaign.id)
            result.append(stats)

        return result, total
