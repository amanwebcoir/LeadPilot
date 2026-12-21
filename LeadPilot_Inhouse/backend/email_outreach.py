"""
Simplified outreach: select campaign → auto-generate from intelligence → send emails.
"""

from sqlalchemy import func
from backend.db import Session, Lead, Campaign, IntelligenceReport
from backend.email_models import EmailCampaign, EmailQueue, EmailLog
from backend.ai_provider import execute_ai_request
from backend.email_sender import get_next_eligible_sender
from datetime import datetime, timezone


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def get_campaign_leads_with_intelligence(campaign_id: int):
    """Get leads for campaign with their intelligence data, ready to email."""
    with Session() as s:
        leads = (
            s.query(Lead)
            .options(Lead.campaign)
            .filter(Lead.campaign_id == campaign_id)
            .all()
        )
        
        result = []
        for lead in leads:
            # Get intelligence report (enrichment data)
            intel = s.query(IntelligenceReport).filter_by(lead_id=lead.id).first()
            
            result.append({
                "id": lead.id,
                "name": lead.business_name,
                "email": lead.email,
                "category": lead.category,
                "score": lead.score,
                "phone": lead.phone,
                "website": lead.website,
                "pain_points": intel.pain_points if intel else "",
                "recommendations": intel.recommendations if intel else "",
                "has_email": bool(lead.email),
                "has_intelligence": bool(intel and intel.pain_points),
            })
        
        return result


def auto_generate_email_for_lead(lead: dict) -> tuple[bool, str, str]:
    """
    Auto-generate email subject & body from lead intelligence.
    Returns (success, subject, body).
    """
    if not lead["has_email"]:
        return False, "", "No email address"
    
    if not lead["has_intelligence"]:
        return False, "", "No intelligence data (run AI Audit first)"
    
    prompt = f"""Generate a short, specific cold email for this prospect.
Business: {lead['name']}
Category: {lead['category']}
Website: {lead['website']}
Pain Points: {lead['pain_points']}
Recommendations: {lead['recommendations']}

Format as:
SUBJECT: ...
BODY: ..."""

    system = "You are writing effective, concise B2B cold emails. Be direct, specific, no fluff."
    
    result = execute_ai_request(
        prompt=prompt,
        system=system,
        task_type="outreach_email",
        temperature=0.7,
    )
    
    if not result.success:
        return False, "", result.error_message
    
    # Parse response
    text = result.content
    lines = text.split("\n")
    subject = ""
    body_lines = []
    in_body = False
    
    for line in lines:
        if line.upper().startswith("SUBJECT:"):
            subject = line.replace("SUBJECT:", "").replace("BODY:", "").strip()
        elif line.upper().startswith("BODY:"):
            in_body = True
        elif in_body:
            body_lines.append(line)
    
    body = "\n".join(body_lines).strip()
    
    if not subject or not body:
        return False, "", "Failed to parse AI response"
    
    return True, subject, body


def create_email_campaign_from_leads(campaign_name: str, campaign_id: int, lead_ids: list) -> tuple[bool, str]:
    """
    Create email campaign and queue emails for selected leads.
    Returns (success, error_message).
    """
    with Session() as s:
        campaign = s.get(Campaign, campaign_id)
        if not campaign:
            return False, "Campaign not found"
        
        # Create email campaign
        email_campaign = EmailCampaign(
            name=f"{campaign_name} - Email",
            status="draft",
            total_leads=len(lead_ids),
        )
        s.add(email_campaign)
        s.flush()
        
        # Queue emails for each lead
        leads = s.query(Lead).filter(Lead.id.in_(lead_ids)).all()
        
        for lead in leads:
            if not lead.email:
                continue
            
            # Generate email
            intel = s.query(IntelligenceReport).filter_by(lead_id=lead.id).first()
            if not intel or not intel.pain_points:
                continue
            
            lead_dict = {
                "name": lead.business_name,
                "email": lead.email,
                "category": lead.category,
                "phone": lead.phone,
                "website": lead.website,
                "pain_points": intel.pain_points or "",
                "recommendations": intel.recommendations or "",
                "has_email": bool(lead.email),
                "has_intelligence": bool(intel and intel.pain_points),
            }
            
            success, subject, body = auto_generate_email_for_lead(lead_dict)
            
            if success:
                queue_item = EmailQueue(
                    campaign_id=email_campaign.id,
                    lead_id=lead.id,
                    recipient_email=lead.email,
                    subject=subject,
                    body=body,
                    status="pending",
                )
                s.add(queue_item)
        
        s.commit()
        return True, ""


def send_queued_campaign_emails(campaign_id: int) -> dict:
    """
    Process all pending emails in campaign.
    Returns stats dict.
    """
    stats = {"sent": 0, "failed": 0, "errors": []}
    
    with Session() as s:
        pending = (
            s.query(EmailQueue)
            .filter_by(campaign_id=campaign_id, status="pending")
            .all()
        )
        
        for email in pending:
            sender, error = get_next_eligible_sender()
            if not sender:
                stats["failed"] += 1
                stats["errors"].append(f"No sender available: {error}")
                email.status = "failed"
                continue
            
            from backend.email_sender import send_email_via_sender
            success, response = send_email_via_sender(
                sender=sender,
                recipient=email.recipient_email,
                subject=email.subject,
                body=email.body,
            )
            
            if success:
                email.status = "sent"
                email.sender_id = sender.id
                email.sent_at = _utcnow()
                sender.total_sent += 1
                stats["sent"] += 1
                
                # Log
                log = EmailLog(
                    campaign_id=campaign_id,
                    lead_id=email.lead_id,
                    recipient=email.recipient_email,
                    sender_id=sender.id,
                    subject=email.subject,
                    status="sent",
                    smtp_response=response,
                )
                s.add(log)
            else:
                email.status = "failed"
                email.attempt_count += 1
                stats["failed"] += 1
                stats["errors"].append(f"{email.recipient_email}: {response}")
                
                log = EmailLog(
                    campaign_id=campaign_id,
                    lead_id=email.lead_id,
                    recipient=email.recipient_email,
                    sender_id=sender.id,
                    subject=email.subject,
                    status="failed",
                    error_message=response,
                )
                s.add(log)
        
        s.commit()
    
    return stats


def get_campaign_email_stats(campaign_id: int) -> dict:
    """Get email stats for a campaign."""
    with Session() as s:
        total = s.query(EmailQueue).filter_by(campaign_id=campaign_id).count() or 0
        sent = s.query(EmailQueue).filter_by(campaign_id=campaign_id, status="sent").count() or 0
        failed = s.query(EmailQueue).filter_by(campaign_id=campaign_id, status="failed").count() or 0
        pending = s.query(EmailQueue).filter_by(campaign_id=campaign_id, status="pending").count() or 0
        
        return {
            "total": total,
            "sent": sent,
            "failed": failed,
            "pending": pending,
        }
