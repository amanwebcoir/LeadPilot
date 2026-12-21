# LeadPilot SMTP Email Infrastructure

## Overview

Complete, production-ready SMTP email infrastructure with:
- **Multiple SMTP Account Management**: Support 1 to 500+ SMTP accounts
- **Persistent Round-Robin Load Balancing**: Automatic failover and rotation
- **Campaign Management**: Create, schedule, and manage email campaigns
- **Smart Queue Processing**: Automatic retries with exponential backoff
- **Health Monitoring**: Track sender health, rate limits, and delivery metrics
- **Encryption**: All passwords encrypted with Fernet symmetric encryption
- **CSV Bulk Import**: Easy account provisioning from spreadsheets
- **Thread-Safe**: Supports concurrent queue processing and SQLite/PostgreSQL

## Architecture

### Database Models (`backend/email_models.py`)

#### 1. **EmailSender**
Represents a configured SMTP account.

```python
EmailSender(
    smtp_host="smtp.gmail.com",
    smtp_port=587,
    encryption_type="starttls",  # none, ssl, starttls
    username="email@gmail.com",
    encrypted_password="...",  # encrypted with Fernet
    sender_name="Company Name",
    sender_email="noreply@company.com",
    
    # Rate limiting
    hourly_limit=100,
    daily_limit=1000,
    
    # Health tracking
    health_status="healthy",  # untested, healthy, warning, failed
    cooldown_until=None,  # datetime when sender is back in service
    
    # Statistics
    total_sent=0,
    total_failed=0,
    last_test_at=None,
    last_sent_at=None,
    
    # Production control
    enabled=True,
    production_active=False,  # Set to True to use in campaigns
    priority=100,  # Lower = tried first (round-robin respects priority)
)
```

#### 2. **SMTPRotationState**
Persistent round-robin pointer survives server restarts.

```python
SMTPRotationState(
    name="default",
    last_sender_id=42,  # Last sender used
    updated_at=datetime.now()
)
```

#### 3. **EmailCampaign**
Email campaign metadata and statistics.

```python
EmailCampaign(
    name="Spring 2024 Outreach",
    subject="Quick tip for {{business_name}}",
    body="Hi {{contact_name}}, ...",
    
    status="draft",  # draft, scheduled, running, paused, completed, stopped
    total_leads=150,
    sent_count=0,
    failed_count=0,
    queued_count=150,
)
```

#### 4. **EmailQueue**
Individual email to be sent with retry metadata.

```python
EmailQueue(
    campaign_id=1,
    lead_id=42,
    recipient_email="contact@business.com",
    subject="Subject",
    body="Body",
    
    status="pending",  # pending, processing, sent, failed, cancelled, retry_scheduled
    sender_id=5,  # Which SMTP account sent this
    
    attempt_count=0,
    max_attempts=5,
    retry_at=None,  # Next retry time (exponential backoff)
)
```

#### 5. **EmailLog**
Immutable log of every send attempt.

```python
EmailLog(
    campaign_id=1,
    lead_id=42,
    recipient="contact@business.com",
    sender_id=5,
    
    status="sent",  # sent or failed
    attempt=1,
    smtp_response="SMTP accepted",
    error_message="",  # Only if failed
    created_at=datetime.now()
)
```

#### 6. **EmailSuppression**
Addresses that should not receive emails.

```python
EmailSuppression(
    email="bounce@example.com",
    reason="hard_bounce",  # bounce, complaint, unsubscribe, etc.
    added_at=datetime.now()
)
```

---

## Core Modules

### 1. SMTP Connection Service (`backend/email_service.py`)

#### `test_smtp_connection(...)`
Test SMTP account credentials before adding.

```python
from backend.email_service import test_smtp_connection

success, error = test_smtp_connection(
    smtp_host="smtp.gmail.com",
    smtp_port=587,
    encryption_type="starttls",
    username="user@gmail.com",
    password="app-password"
)

if success:
    print("Connection OK")
else:
    print(f"Connection failed: {error}")
```

#### `send_smtp_email(...)`
Send a single email via SMTP.

```python
from backend.email_service import send_smtp_email

success, response = send_smtp_email(
    smtp_host="smtp.gmail.com",
    smtp_port=587,
    encryption_type="starttls",
    username="user@gmail.com",
    password="app-password",
    sender_email="noreply@company.com",
    sender_name="My Company",
    recipient="contact@business.com",
    subject="Hello World",
    body="This is a test email."
)
```

### 2. Account Management (`backend/email_manager.py`)

#### `create_sender(...)`
Create a new SMTP account programmatically.

```python
from backend.email_manager import create_sender

sender, error = create_sender(
    smtp_host="smtp.gmail.com",
    smtp_port=587,
    encryption_type="starttls",
    username="user@gmail.com",
    password="app-password",
    sender_name="Company",
    sender_email="noreply@company.com",
    hourly_limit=100,
    daily_limit=1000,
    priority=100
)

if sender:
    print(f"Created sender {sender.id}")
else:
    print(f"Error: {error}")
```

#### `parse_csv_import(...)`
Validate CSV for bulk import.

```python
from backend.email_manager import parse_csv_import

csv_content = """smtp_host,smtp_port,encryption_type,username,password,sender_name,sender_email,hourly_limit,daily_limit
smtp.gmail.com,587,starttls,user1@gmail.com,pass1,Company1,noreply1@company.com,100,1000
smtp.outlook.com,587,starttls,user2@outlook.com,pass2,Company2,noreply2@company.com,50,500"""

valid_rows, errors = parse_csv_import(csv_content)
print(f"Valid rows: {len(valid_rows)}, Errors: {len(errors)}")
```

#### `import_smtp_accounts(...)`
Import validated rows into database.

```python
from backend.email_manager import import_smtp_accounts

imported, errors = import_smtp_accounts(valid_rows)
print(f"Imported {imported} accounts")
if errors:
    print(f"Errors: {errors}")
```

#### `get_sender_safe(...)`
Retrieve sender data with masked password (safe for API responses).

```python
from backend.email_manager import get_sender_safe

sender = get_sender_safe(sender_id=5)
# sender['masked_password'] = "app-...word" (never plaintext)
```

### 3. Round-Robin Selector (`backend/email_sender.py`)

#### `get_next_eligible_sender()`
Select the next SMTP account for sending.

```python
from backend.email_sender import get_next_eligible_sender

sender, error = get_next_eligible_sender()

if sender:
    # Use sender.smtp_host, sender.username, etc.
    print(f"Selected sender: {sender.sender_email}")
else:
    print(f"No eligible senders: {error}")
```

**Selection algorithm:**
1. Filter enabled + production_active + health_status in (healthy, unknown)
2. Sort by priority (ascending)
3. Find next sender after last_sender_id
4. Wrap around to start if needed
5. Check hourly limit (messages in last 60 min < hourly_limit)
6. Check daily limit (messages in last 24 hours < daily_limit)
7. Check cooldown (not in cooldown period)
8. Update rotation pointer and return

#### `mark_sender_cooldown(...)`
Put sender on cooldown after repeated failures.

```python
from backend.email_sender import mark_sender_cooldown

success, error = mark_sender_cooldown(sender_id=5, minutes=30)
# Sender will not be selected for 30 minutes
```

#### `reset_sender_cooldown(...)`
Clear cooldown and restore sender to healthy.

```python
from backend.email_sender import reset_sender_cooldown

success, error = reset_sender_cooldown(sender_id=5)
```

### 4. Campaign Manager (`backend/email_campaign.py`)

#### `create_campaign(...)`
Create a new email campaign in draft status.

```python
from backend.email_campaign import create_campaign

campaign, error = create_campaign(
    name="Spring Outreach",
    subject="Quick tip for {{business}}",
    body="Hi {{contact}}, ..."
)
```

#### `schedule_campaign(...)`
Populate queue from leads and transition to scheduled.

```python
from backend.email_campaign import schedule_campaign

success, error = schedule_campaign(
    campaign_id=1,
    lead_ids=[1, 2, 3, 4, 5]  # Only leads with email addresses will be queued
)

if success:
    print("Campaign scheduled - ready to start")
```

#### Campaign Status Transitions

```
draft → scheduled → running → [paused ↔ running] → completed
            ↓
        stopped (from any state)
```

```python
from backend.email_campaign import (
    start_campaign, pause_campaign, resume_campaign, stop_campaign
)

start_campaign(campaign_id=1)      # scheduled → running
pause_campaign(campaign_id=1)       # running → paused
resume_campaign(campaign_id=1)      # paused → running
stop_campaign(campaign_id=1)        # any → stopped
```

#### `get_campaign_stats(...)`
Get campaign statistics.

```python
from backend.email_campaign import get_campaign_stats

stats = get_campaign_stats(campaign_id=1)
print(stats)
# {
#   'id': 1,
#   'name': 'Spring Outreach',
#   'status': 'running',
#   'total_leads': 150,
#   'sent': 45,
#   'failed': 2,
#   'pending': 103,
#   'created_at': '2024-01-15T...',
#   'started_at': '2024-01-15T...'
# }
```

### 5. Queue Workers (`backend/email_queue.py`)

#### `get_pending_emails(...)`
Fetch batch of pending emails for processing.

```python
from backend.email_queue import get_pending_emails

emails = get_pending_emails(batch_size=10)
# Returns list of dicts with email data
```

#### `process_email(...)`
Send a single email from queue.

```python
from backend.email_queue import process_email

email_data = {
    'id': 123,
    'campaign_id': 1,
    'lead_id': 42,
    'recipient_email': 'contact@example.com',
    'subject': 'Hello',
    'body': 'Hi there',
    'attempt_count': 0,
    'max_attempts': 5
}

success, message = process_email(email_data)

if success:
    print(f"Email sent: {message}")
else:
    print(f"Send failed: {message}")
    # Automatically scheduled for retry with exponential backoff
```

**Retry logic:**
- Attempt 1: immediate retry
- Attempt 2: 5 minutes
- Attempt 3: 15 minutes
- Attempt 4: 45 minutes
- Attempt 5: 2 hours
- After max_attempts: marked as failed

#### `get_retry_emails(...)`
Get emails scheduled for retry that are ready.

```python
from backend.email_queue import get_retry_emails

emails = get_retry_emails(batch_size=5)
for email in emails:
    process_email(email)
```

#### `suppress_email(...)`
Add email to suppression list.

```python
from backend.email_queue import suppress_email

success, error = suppress_email(
    email="bounce@example.com",
    reason="hard_bounce"
)
```

#### `is_suppressed(...)`
Check if email is suppressed.

```python
from backend.email_queue import is_suppressed

if is_suppressed("bounce@example.com"):
    print("Will not send to this address")
```

---

## FastAPI Routes

### SMTP Account Management

#### `GET /api/email/senders`
List all SMTP senders.

**Response:**
```json
{
  "senders": [
    {
      "id": 1,
      "sender_email": "noreply@company.com",
      "smtp_host": "smtp.gmail.com",
      "enabled": true,
      "production_active": true,
      "health_status": "healthy",
      "total_sent": 1234,
      "total_failed": 2,
      "last_sent_at": "2024-01-15T10:30:00"
    }
  ],
  "total": 1
}
```

#### `POST /api/email/senders`
Create new SMTP sender (tests connection first).

**Request:**
```json
{
  "smtp_host": "smtp.gmail.com",
  "smtp_port": 587,
  "encryption_type": "starttls",
  "username": "user@gmail.com",
  "password": "app-password",
  "sender_name": "My Company",
  "sender_email": "noreply@company.com",
  "hourly_limit": 100,
  "daily_limit": 1000,
  "priority": 100
}
```

**Response:**
```json
{
  "ok": true,
  "id": 5
}
```

#### `POST /api/email/senders/{sender_id}/test`
Test SMTP connection.

#### `POST /api/email/senders/{sender_id}/update`
Update sender settings (enabled, production_active, limits, priority).

#### `POST /api/email/senders/{sender_id}/delete`
Delete sender.

#### `POST /api/email/senders/import`
Bulk import from CSV.

**Request:**
```form
csv_content=
smtp.gmail.com,587,starttls,user@gmail.com,password,Company,noreply@company.com,100,1000
```

**Response:**
```json
{
  "imported": 5,
  "errors": []
}
```

#### `POST /api/email/send-test`
Send test email to verify sender works.

**Request:**
```json
{
  "sender_id": 5,
  "test_recipient": "test@example.com",
  "test_subject": "Test",
  "test_body": "Test message"
}
```

### Campaign Management

#### `GET /api/email/campaigns`
List all campaigns.

#### `POST /api/email/campaigns`
Create campaign.

#### `POST /api/email/campaigns/{campaign_id}/schedule`
Schedule campaign with leads.

#### `POST /api/email/campaigns/{campaign_id}/start`
Start running campaign.

#### `POST /api/email/campaigns/{campaign_id}/pause`
Pause campaign.

#### `POST /api/email/campaigns/{campaign_id}/resume`
Resume paused campaign.

#### `POST /api/email/campaigns/{campaign_id}/stop`
Stop campaign immediately.

### Queue Management

#### `POST /api/email/queue/process`
Process batch of pending emails (call this periodically).

**Response:**
```json
{
  "processed": 5,
  "results": [
    {
      "id": 123,
      "success": true,
      "message": "Email sent successfully"
    }
  ]
}
```

#### `POST /api/email/queue/process-retries`
Process emails scheduled for retry.

#### `GET /api/email/queue/status`
Get queue status for campaign.

**Response:**
```json
{
  "total": 150,
  "pending": 100,
  "processing": 2,
  "sent": 45,
  "failed": 3,
  "retry_scheduled": 0,
  "cancelled": 0
}
```

#### `POST /api/email/suppress`
Add email to suppression list.

---

## Usage Examples

### 1. Add SMTP Account via API

```python
import requests

# 1. Create account
response = requests.post('http://localhost:8000/api/email/senders', json={
    'smtp_host': 'smtp.gmail.com',
    'smtp_port': 587,
    'encryption_type': 'starttls',
    'username': 'user@gmail.com',
    'password': 'app-specific-password',
    'sender_name': 'My Company',
    'sender_email': 'noreply@mycompany.com',
    'hourly_limit': 100,
    'daily_limit': 1000,
    'priority': 100
})

sender_id = response.json()['id']
print(f"Created sender {sender_id}")

# 2. Set as production active
requests.post(f'http://localhost:8000/api/email/senders/{sender_id}/update', 
    json={'production_active': True})

print("Sender ready for campaigns")
```

### 2. Create and Send Campaign

```python
# 1. Create campaign
campaign_response = requests.post('http://localhost:8000/api/email/campaigns', json={
    'name': 'Spring Outreach 2024',
    'subject': 'Quick growth tip for {{business_name}}',
    'body': 'Hi there,\n\nWe noticed your business...'
})

campaign_id = campaign_response.json()['id']

# 2. Get leads from LeadPilot database
response = requests.get('http://localhost:8000/api/leads')
lead_ids = [lead['id'] for lead in response.json() if lead['email']]

# 3. Schedule campaign
requests.post(f'http://localhost:8000/api/email/campaigns/{campaign_id}/schedule',
    json={'lead_ids': lead_ids})

# 4. Start sending
requests.post(f'http://localhost:8000/api/email/campaigns/{campaign_id}/start')

# 5. Check status
status = requests.get(f'http://localhost:8000/api/email/queue/status?campaign_id={campaign_id}').json()
print(f"Pending: {status['pending']}, Sent: {status['sent']}, Failed: {status['failed']}")
```

### 3. Bulk Import SMTP Accounts

```python
csv_data = """smtp_host,smtp_port,encryption_type,username,password,sender_name,sender_email,hourly_limit,daily_limit
smtp.gmail.com,587,starttls,account1@gmail.com,pass1,Company1,noreply1@company.com,150,2000
smtp.outlook.com,587,starttls,account2@outlook.com,pass2,Company2,noreply2@company.com,100,1500
smtp.mailgun.org,587,starttls,account3@mailgun.org,pass3,Company3,noreply3@company.com,200,3000"""

response = requests.post('http://localhost:8000/api/email/senders/import',
    data={'csv_content': csv_data})

result = response.json()
print(f"Imported {result['imported']} accounts")
if result['errors']:
    for error in result['errors']:
        print(f"  Error: {error}")
```

### 4. Process Queue Periodically (e.g., via cron job)

```python
import requests
import time

while True:
    # Process pending emails
    response = requests.post('http://localhost:8000/api/email/queue/process')
    result = response.json()
    
    if result['processed'] > 0:
        print(f"Processed {result['processed']} emails")
        for item in result['results']:
            status = "✓" if item['success'] else "✗"
            print(f"  {status} Email {item['id']}: {item['message']}")
    
    # Process retries
    response = requests.post('http://localhost:8000/api/email/queue/process-retries')
    result = response.json()
    if result['processed'] > 0:
        print(f"Processed {result['processed']} retries")
    
    # Wait before next batch
    time.sleep(5)
```

---

## Configuration

### Environment Variables

Add to `.env`:

```bash
# Optional: custom encryption key (auto-generated if missing)
LEADPILOT_ENCRYPTION_KEY=your-fernet-key-here
```

### Rate Limiting Best Practices

Different providers have different limits:

- **Gmail**: ~100-150 emails/hour with app passwords
- **Outlook**: ~100 emails/hour
- **SendGrid-like**: 1000s/hour (depends on plan)

Configure conservatively:
```python
# Conservative: 50/hour, 500/day
create_sender(..., hourly_limit=50, daily_limit=500)

# Moderate: 100/hour, 1000/day
create_sender(..., hourly_limit=100, daily_limit=1000)

# Aggressive: 300/hour, 5000/day (high-volume sender)
create_sender(..., hourly_limit=300, daily_limit=5000)
```

---

## Security Considerations

1. **Password Encryption**: All SMTP passwords encrypted with Fernet (AES-128)
2. **Never Log Passwords**: APIs always return masked passwords
3. **Environment Key**: `LEADPILOT_ENCRYPTION_KEY` stored in `.env` (never committed)
4. **SQL Injection Protection**: All queries use SQLAlchemy ORM
5. **Thread Safety**: Round-robin uses locks for concurrent access
6. **Rate Limiting**: Built-in hourly/daily limits prevent account abuse

---

## Testing

Run test suite:

```bash
pytest tests/test_email_service.py::TestEmailModels -v
pytest tests/test_email_service.py::TestEmailManager -v
pytest tests/test_email_service.py::TestRoundRobin -v
pytest tests/test_email_service.py::TestSecurity -v
```

---

## Troubleshooting

### "No eligible senders configured"
- Check that at least one sender has `enabled=true` and `production_active=true`
- Verify sender health_status is not "failed"
- Check cooldown periods haven't been exceeded

### "SMTP Connection failed: Authentication failed"
- Verify username and password are correct
- For Gmail: use app-specific password, not account password
- For Outlook: ensure account is properly configured
- Test connection via `/api/email/senders/{id}/test`

### "Hourly limit reached"
- Check campaign rate limits
- Monitor EmailLog table for actual send volume
- Increase hourly_limit if appropriate

### Encryption key issues
- If error: "Failed to decrypt sender password", encryption key may have changed
- Regenerate key: will auto-generate and print to logs
- Set `LEADPILOT_ENCRYPTION_KEY` permanently in `.env`

---

## Performance Notes

- **Queue Processing**: Can handle 1000s of emails per batch
- **Round-Robin**: O(n) where n = number of senders
- **Rate Limit Checks**: Uses single DB query with aggregation
- **Concurrency**: SQLite compatible, production-ready for PostgreSQL
- **Indexing**: Optimized indexes on campaign_id, status, retry_at, created_at

---

## Future Enhancements

- [ ] Webhook delivery tracking (opens, clicks, bounces)
- [ ] A/B testing for subject lines
- [ ] Advanced scheduling (send time optimization)
- [ ] Template variables and personalization
- [ ] Attachment support
- [ ] HTML email rendering
- [ ] Unsubscribe link tracking
- [ ] DKIM/SPF validation
