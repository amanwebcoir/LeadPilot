import threading
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from backend.db import Base, Campaign, Lead, Session, engine
from backend.email_models import EmailCampaign, EmailLog, EmailQueue, EmailSender
from backend.email_queue import (
    _PROCESSING_LOCK_TIMEOUT,
    _utcnow,
    get_pending_emails,
    get_retry_emails,
    process_email,
)

Base.metadata.create_all(engine)


@pytest.fixture
def queue_item():
    suffix = uuid.uuid4().hex
    with Session() as session:
        source_campaign = Campaign(name=f"Claim Source {suffix}")
        session.add(source_campaign)
        session.flush()
        lead = Lead(
            campaign_id=source_campaign.id,
            business_name=f"Claim Lead {suffix}",
            email=f"{suffix}@example.com",
        )
        session.add(lead)
        email_campaign = EmailCampaign(
            name=f"Claim Campaign {suffix}",
            status="running",
            total_leads=1,
            queued_count=1,
        )
        session.add(email_campaign)
        session.flush()
        queue = EmailQueue(
            campaign_id=email_campaign.id,
            lead_id=lead.id,
            recipient_email=lead.email,
            subject="Atomic claim test",
            body="Mock only",
        )
        session.add(queue)
        session.commit()
        item = {
            "id": queue.id,
            "campaign_id": email_campaign.id,
            "lead_id": lead.id,
            "recipient_email": queue.recipient_email,
            "subject": queue.subject,
            "body": queue.body,
            "attempt_count": queue.attempt_count,
            "max_attempts": queue.max_attempts,
        }
        queue_id = queue.id
        email_campaign_id = email_campaign.id
        lead_id = lead.id
        source_campaign_id = source_campaign.id

    yield item

    with Session() as session:
        session.query(EmailLog).filter_by(campaign_id=email_campaign_id).delete(
            synchronize_session=False
        )
        session.query(EmailQueue).filter_by(id=queue_id).delete(synchronize_session=False)
        session.query(EmailCampaign).filter_by(id=email_campaign_id).delete(
            synchronize_session=False
        )
        session.query(EmailSender).delete(synchronize_session=False)
        session.query(Lead).filter_by(id=lead_id).delete(synchronize_session=False)
        session.query(Campaign).filter_by(id=source_campaign_id).delete(
            synchronize_session=False
        )
        session.commit()


def test_concurrent_workers_cannot_claim_the_same_pending_item(queue_item):
    barrier = threading.Barrier(3)

    def claim():
        barrier.wait()
        return get_pending_emails(batch_size=1)

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(claim) for _ in range(2)]
        barrier.wait()
        results = [future.result(timeout=10) for future in futures]

    claimed = [item for batch in results for item in batch]
    assert len(claimed) == 1
    assert claimed[0]["id"] == queue_item["id"]
    assert claimed[0]["claim_token"]


def test_expired_processing_claim_can_be_recovered(queue_item):
    first_claim = get_pending_emails(batch_size=1)[0]
    with Session() as session:
        queue = session.get(EmailQueue, queue_item["id"])
        queue.claimed_at = _utcnow() - _PROCESSING_LOCK_TIMEOUT - timedelta(seconds=1)
        session.commit()

    recovered = get_pending_emails(batch_size=1)

    assert len(recovered) == 1
    assert recovered[0]["id"] == queue_item["id"]
    assert recovered[0]["claim_token"] != first_claim["claim_token"]
    assert recovered[0]["claimed_from_status"] == "pending"


def test_retry_claims_are_atomic_and_do_not_claim_pending_items(queue_item):
    with Session() as session:
        queue = session.get(EmailQueue, queue_item["id"])
        queue.status = "retry_scheduled"
        queue.retry_at = _utcnow() - timedelta(seconds=1)
        session.commit()

    claimed = get_retry_emails(batch_size=1)

    assert len(claimed) == 1
    assert claimed[0]["id"] == queue_item["id"]
    assert claimed[0]["claimed_from_status"] == "retry_scheduled"
    assert get_pending_emails(batch_size=1) == []


def test_concurrent_process_calls_send_only_once(queue_item, monkeypatch):
    from backend import email_sender

    monkeypatch.setenv("SMTP_ENV_ENABLED", "true")
    monkeypatch.setenv("SMTP_ENV_HOST", "smtp.example.com")
    monkeypatch.setenv("SMTP_ENV_PORT", "587")
    monkeypatch.setenv("SMTP_ENV_ENCRYPTION_TYPE", "starttls")
    monkeypatch.setenv("SMTP_ENV_USERNAME", "queue-test@example.com")
    monkeypatch.setenv("SMTP_ENV_PASSWORD", "dummy-queue-password")
    monkeypatch.setenv("SMTP_ENV_SENDER_EMAIL", "queue-test@example.com")
    monkeypatch.setattr(email_sender, "_environment_sender_cache", None)

    send_started = threading.Event()
    allow_send_to_finish = threading.Event()
    barrier = threading.Barrier(3)
    send_calls = []

    def mocked_send(*args, **kwargs):
        send_calls.append(True)
        send_started.set()
        assert allow_send_to_finish.wait(timeout=5)
        return True, "SMTP accepted"

    monkeypatch.setattr(email_sender, "test_smtp_connection", lambda *args: (True, ""))
    monkeypatch.setattr(email_sender, "send_smtp_email", mocked_send)

    def process_copy():
        barrier.wait()
        return process_email(dict(queue_item))

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(process_copy) for _ in range(2)]
        barrier.wait()
        assert send_started.wait(timeout=5)
        allow_send_to_finish.set()
        results = [future.result(timeout=10) for future in futures]

    assert sum(success for success, _ in results) == 1
    assert send_started.is_set()
    assert len(send_calls) == 1
    with Session() as session:
        queue = session.get(EmailQueue, queue_item["id"])
        assert queue.status == "sent"
        assert queue.attempt_count == 1


def _create_database_sender():
    from backend.security import encrypt_key

    with Session() as session:
        sender = EmailSender(
            smtp_host="smtp.example.com",
            smtp_port=587,
            encryption_type="starttls",
            username="database-sender@example.com",
            encrypted_password=encrypt_key("dummy-database-password"),
            sender_email="database-sender@example.com",
            health_status="healthy",
            enabled=True,
            production_active=True,
        )
        session.add(sender)
        session.commit()
        return sender.id


def test_database_sender_authentication_failure_marks_sender_invalid(
    queue_item, monkeypatch
):
    from backend import email_queue, email_sender

    sender_id = _create_database_sender()
    with Session() as session:
        sender = session.get(EmailSender, sender_id)
    monkeypatch.setattr(email_queue, "get_next_eligible_sender", lambda: (sender, ""))
    monkeypatch.setattr(
        email_sender,
        "send_smtp_email",
        lambda **kwargs: (
            False,
            "SMTP authentication failed; check the configured username and password.",
        ),
    )

    success, message = process_email(queue_item)

    assert success is False
    assert "Permanent credential failure" in message
    with Session() as session:
        assert session.get(EmailQueue, queue_item["id"]).status == "failed"
        assert session.get(EmailSender, sender_id).health_status == "credentials_invalid"
        log = session.query(EmailLog).filter_by(campaign_id=queue_item["campaign_id"]).one()
        assert log.sender_id == sender_id


def test_database_sender_network_failure_retries_without_invalidating_credentials(
    queue_item, monkeypatch
):
    from backend import email_queue, email_sender

    sender_id = _create_database_sender()
    with Session() as session:
        sender = session.get(EmailSender, sender_id)
    monkeypatch.setattr(email_queue, "get_next_eligible_sender", lambda: (sender, ""))
    monkeypatch.setattr(
        email_sender,
        "send_smtp_email",
        lambda **kwargs: (False, "Send failed: Connection timed out"),
    )

    success, _ = process_email(queue_item)

    assert success is False
    with Session() as session:
        queue = session.get(EmailQueue, queue_item["id"])
        sender = session.get(EmailSender, sender_id)
        assert queue.status == "retry_scheduled"
        assert queue.attempt_count == 1
        assert sender.health_status == "healthy"
        assert sender.total_failed == 1
