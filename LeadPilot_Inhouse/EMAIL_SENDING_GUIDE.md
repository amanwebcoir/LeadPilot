# Email Sending & Tracking System

## Overview

LeadPilot now includes a complete email sending and tracking system with:

- **Background Email Worker**: Automatic queue processing with retry logic
- **Round-Robin Sender Selection**: Distributes emails across multiple SMTP accounts
- **Email Tracking**: Full delivery logging with status tracking
- **Campaign Management**: Manage email campaigns tied to lead campaigns
- **Failure Handling**: Exponential backoff retries and sender health monitoring
- **Suppression List**: Prevent sending to bounced/invalid emails

## Architecture

### Components

1. **Email Runner** (`backend/email_runner.py`)
   - Background worker thread pool
   - Processes pending and retry emails in batches
   - Runs continuously during app lifecycle

2. **Email Queue** (`backend/email_queue.py`)
   - Dequeue pending emails
   - Process emails with sender selection
   - Log delivery attempts
   - Schedule retries with exponential backoff

3. **Email Sender** (`backend/email_sender.py`)
   - Round-robin sender selection
   - Rate limiting per sender
   - Cooldown management
   - Health status tracking

4. **Email Outreach** (`backend/email_outreach.py`)
   - Orchestrate email campaigns
   - Auto-generate emails from lead intelligence
   - Queue emails for delivery
   - Track campaign performance

### Database Schema

#### Email Senders
```
email_senders:
  - id (PK)
  - smtp_host, smtp_port, encryption_type
  - username, encrypted_password
  - sender_name, sender_email
  - priority, enabled, production_active
  - hourly_limit, daily_limit
  - health_status, cooldown_until
  - total_sent, total_failed
  - created_at, updated_at
```

#### Email Campaigns
```
email_campaigns:
  - id (PK)
  - source_campaign_id (FK to leads.campaign_id)
  - name, subject, body
  - status (draft, scheduled, running, paused, completed)
  - queued_count, sent_count, failed_count
  - created_at, started_at, finished_at
```

#### Email Queue
```
email_queue:
  - id (PK)
  - campaign_id (FK)
  - lead_id (FK)
  - recipient_email
  - subject, body
  - status (pending, processing, sent, failed, cancelled, retry_scheduled)
  - sender_id (FK)
  - attempt_count, max_attempts
  - retry_at (for scheduled retries)
  - created_at, sent_at
```

#### Email Logs
```
email_logs:
  - id (PK)
  - campaign_id (FK), lead_id (FK)
  - recipient, sender_id (FK)
  - subject, status (sent, failed, etc)
  - attempt, smtp_response, error_message
  - created_at
```

## Setup

### 1. Configure SMTP Accounts

Add SMTP senders via API:

```bash
curl -X POST http://localhost:8000/api/email/senders \
  -H "Content-Type: multipart/form-data" \
  -F "smtp_host=smtp.gmail.com" \
  -F "smtp_port=587" \
  -F "encryption_type=starttls" \
  -F "username=your-email@gmail.com" \
  -F "password=your-app-password" \
  -F "sender_name=YourName" \
  -F "sender_email=your-email@gmail.com" \
  -F "hourly_limit=50" \
  -F "daily_limit=500" \
  -F "priority=100"
```

Or use the UI at **Settings → SMTP Senders**.

### 2. Import CSV of Senders

Format:
```
smtp_host,smtp_port,encryption_type,username,password,sender_name,sender_email,hourly_limit,daily_limit
smtp.gmail.com,587,starttls,email1@gmail.com,apppass1,Name One,email1@gmail.com,50,500
smtp.gmail.com,587,starttls,email2@gmail.com,apppass2,Name Two,email2@gmail.com,50,500
```

API:
```bash
curl -X POST http://localhost:8000/api/email/senders/import \
  -F "csv_content=@senders.csv"
```

### 3. Test Connection

```bash
curl -X POST http://localhost:8000/api/email/senders/{sender_id}/test
```

## Usage

### Create Email Campaign

1. Go to **Outreach** tab
2. Select a campaign
3. Click **Generate Emails** to auto-create emails from lead intelligence
4. Review and edit generated emails
5. Click **Send** to queue for delivery

### API: Generate Emails

```bash
curl -X POST http://localhost:8000/api/outreach/campaign/{campaign_id}/generate
```

Returns:
```json
{
  "success": true,
  "generated": 25,
  "errors": []
}
```

### API: Send Emails

```bash
curl -X POST http://localhost:8000/api/outreach/campaign/{campaign_id}/send
```

The background worker automatically processes queued emails.

### API: Track Performance

```bash
curl http://localhost:8000/api/outreach/campaign/{campaign_id}/stats
```

Returns:
```json
{
  "sent": 15,
  "failed": 2,
  "pending": 8,
  "processing": 0,
  "cancelled": 0,
  "retry_scheduled": 3,
  "sent_today": 10,
  "total_logs": 20
}
```

### API: View Logs

```bash
curl http://localhost:8000/api/outreach/campaign/{campaign_id}/logs?limit=50
```

Returns:
```json
{
  "logs": [
    {
      "id": 1,
      "recipient": "contact@example.com",
      "subject": "Partnership Opportunity",
      "status": "sent",
      "sent_at": "2024-01-15T10:30:00Z",
      "error": null
    }
  ]
}
```

## Email Processing Flow

```
1. Queue Email
   → Status: pending
   
2. Background Worker Picks Up
   → Check if on suppression list
   → Select sender via round-robin
   → Check rate limits
   → Status: processing
   
3. Send Attempt
   ✓ Success
     → Status: sent
     → Log attempt
     → Update sender stats
     → Update campaign counts
     
   ✗ Failure
     → Log attempt
     → If attempts < max_attempts:
       → Calculate backoff (5m, 15m, 45m, 2h, 6h)
       → Status: retry_scheduled
       → Set retry_at timestamp
     → Else:
       → Status: failed
       → Mark campaign as failed
       → Consider sender for cooldown
```

## Retry Logic

**Exponential backoff after failures:**
- Attempt 1 failure → Retry after 5 minutes
- Attempt 2 failure → Retry after 15 minutes
- Attempt 3 failure → Retry after 45 minutes
- Attempt 4 failure → Retry after 2 hours
- Attempt 5 failure → Retry after 6 hours
- Max attempts (5) → Mark as failed

**Sender Health Management:**
- Track consecutive failures per sender
- After 3+ failures: Mark as "warning"
- After 5+ failures: Put on 30-min cooldown
- Automatically recover to "healthy" after successful send

## Rate Limiting

Each SMTP sender has configurable limits:

- **Hourly Limit**: Max emails in a 60-minute window
- **Daily Limit**: Max emails in a 24-hour window

The round-robin selector automatically skips senders that have hit their limits.

## Suppression List

Add email addresses to suppression list:

```bash
curl -X POST http://localhost:8000/api/email/suppress \
  -F "email=bounced@example.com" \
  -F "reason=bounce"
```

Suppressed emails:
- Skip sending
- Log with status "cancelled"
- Prevent retries

## Monitoring & Debugging

### Check Worker Status

```python
from backend.email_runner import _email_runner_active, get_email_send_stats

# Check if worker is running
print(f"Worker active: {_email_runner_active}")

# Get global stats
stats = get_email_send_stats()
print(stats)
```

### View Email Logs

```python
from backend.email_runner import get_email_logs

# Get recent logs for a campaign
logs = get_email_logs(campaign_id=1, limit=50)
for log in logs:
    print(f"{log['recipient']}: {log['status']} - {log['error']}")
```

### Check Sender Health

```bash
curl http://localhost:8000/api/email/senders
```

Returns sender health status, rate limit usage, and stats.

## Troubleshooting

### Worker Not Processing Emails

1. Check app startup logs for email runner initialization
2. Verify SMTP senders are enabled and production_active=true
3. Check sender health status - may be on cooldown
4. Verify rate limits haven't been exceeded
5. Check database for queue entries with correct status

### High Failure Rate

1. Check SMTP credential validity
2. Test SMTP connection: `POST /api/email/senders/{id}/test`
3. Review error messages in email_logs table
4. Check sender cooldown status
5. Verify recipient email format and suppression list

### Performance Issues

1. Increase batch sizes in `email_runner.py` (_email_worker_loop)
2. Add more worker threads (default: 3)
3. Distribute across multiple senders
4. Check database indexes are created
5. Monitor CPU and I/O on sending process

## Configuration

Edit `backend/email_runner.py` to customize:

```python
# Batch sizes
batch_size = 10  # Pending emails per cycle
retry_batch_size = 5  # Retry emails per cycle

# Timing
retry_check_interval = 30  # Seconds between retry checks
sleep_interval = 2  # Sleep between cycles (prevents busy-waiting)

# Worker pool
max_workers = 3  # Number of concurrent send threads
```

## Best Practices

1. **Test First**: Always test SMTP credentials before production
2. **Gradual Scaling**: Start with low rate limits, increase as needed
3. **Multiple Senders**: Use 3+ SMTP accounts to avoid reputation damage
4. **Monitor Health**: Check sender health regularly
5. **Suppress Bounces**: Add bounced emails to suppression list
6. **Review Logs**: Regularly review failed sends for patterns
7. **Respect Limits**: Follow ISP sending limits (typically 100-500/hour per domain)
8. **Warm Up**: Gradually increase send volume for new senders

## API Reference

### SMTP Senders

- `GET /api/email/senders` - List all senders
- `GET /api/email/senders/{id}` - Get sender details
- `POST /api/email/senders` - Create sender
- `POST /api/email/senders/{id}/test` - Test connection
- `POST /api/email/senders/{id}/toggle` - Enable/disable
- `DELETE /api/email/senders/{id}` - Delete sender
- `POST /api/email/senders/import` - Import CSV

### Email Campaigns

- `GET /api/outreach/campaigns` - List campaigns
- `GET /api/outreach/campaign/{id}/leads` - Get leads for campaign
- `POST /api/outreach/campaign/{id}/generate` - Generate emails
- `POST /api/outreach/campaign/{id}/send` - Send queued emails
- `GET /api/outreach/campaign/{id}/stats` - Get campaign stats
- `GET /api/outreach/campaign/{id}/logs` - Get delivery logs

### Suppression

- `POST /api/email/suppress` - Add email to suppression list
- `GET /api/email/suppression` - List suppressed emails

## Future Enhancements

- [ ] Email templates with variable substitution
- [ ] A/B testing subject lines
- [ ] Delivery metrics dashboard
- [ ] Webhook integrations (Zapier, etc.)
- [ ] Bounce handling automation
- [ ] Engagement tracking (opens, clicks)
- [ ] Scheduled send times
- [ ] Email frequency capping per recipient
- [ ] Warm-up sequences for new senders
