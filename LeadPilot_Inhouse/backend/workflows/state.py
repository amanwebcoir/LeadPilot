"""Workflow state definition. Never store API keys or SMTP passwords here."""

from typing import Any, TypedDict

SECRET_KEYS = frozenset({
    "api_key",
    "groq_api_key",
    "serper_api_key",
    "smtp_password",
    "password",
    "encrypted_password",
    "secret",
    "token",
})


class LeadWorkflowState(TypedDict, total=False):
    thread_id: str
    lead_id: int | None
    campaign_id: int | None
    business_name: str
    website: str
    email: str
    phone: str
    category: str
    is_valid: bool
    is_duplicate: bool
    enrichment_status: str  # pending, complete, incomplete
    intelligence_score: int
    confidence_score: int
    qualified: bool
    email_generated: bool
    email_subject: str
    email_body: str
    approval_status: str  # pending_approval, approved, rejected
    smtp_quota_paused: bool
    email_sent: bool
    reply_detected: bool
    reply_category: str
    unsubscribed: bool
    hard_bounce: bool
    followup_scheduled: bool
    current_node: str
    status: str  # running, paused, waiting_approval, completed, skipped, failed
    errors: list[str]
    notes: list[str]


def sanitize_state_for_checkpoint(state: dict[str, Any]) -> dict[str, Any]:
    """Strip any accidental secret keys before persisting workflow state."""
    return {
        k: v
        for k, v in state.items()
        if k.lower() not in SECRET_KEYS
    }
