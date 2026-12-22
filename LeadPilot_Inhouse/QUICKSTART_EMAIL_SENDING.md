# Email Sending Quick Start

## 30-Second Setup

### 1. Start the App
```bash
uvicorn app:app --reload
```
Email worker starts automatically ✓

### 2. Add SMTP Account
Go to **Settings → SMTP Senders** or use API:
```bash
curl -X POST http://localhost:8000/api/email/senders \
  -F "smtp_host=smtp.gmail.com" \
  -F "smtp_port=587" \
  -F "encryption_type=starttls" \
  -F "username=your@gmail.com" \
  -F "password=your-app-password" \
  -F "sender_name=Your Name" \
  -F "sender_email=your@gmail.com" \
  -F "hourly_limit=50" \
  -F "daily_limit=500" \
  -F "priority=100"
```

### 3. Test Connection
```bash
curl -X POST http://localhost:8000/api/email/senders/1/test
```
Should return success ✓

### 4. Create Campaign & Send

**Via UI:**
1. Go to **Outreach** tab
2. Select lead campaign
3. Click "Generate Emails"
4. Click "Send"

**Via API:**
```bash
# Generate emails
curl -X POST http://localhost:8000/api/outreach/campaign/1/generate

# Send them
curl -X POST http://localhost:8000/api/outreach/campaign/1/send

# Check progress
curl http://localhost:8000/api/outreach/campaign/1/stats
```

---

## Key APIs

### Send Test Email
```bash
curl -X POST http://localhost:8000/api/email/send-test \
  -F "sender_id=1" \
  -F "recipient=test@example.com" \
  -F "subject=Test" \
  -F "body=Hello World"
```

### View Delivery Logs
```bash
curl http://localhost:8000/api/outreach/campaign/1/logs?limit=50
```

### Check Campaign Stats
```bash
curl http://localhost:8000/api/outreach/campaign/1/stats
```

Returns:
```json
{
  "sent": 15,
  "failed": 2,
  "pending": 8,
  "processing": 0,
  "retry_scheduled": 3
}
```

### Suppress an Email (Bounce)
```bash
curl -X POST http://localhost:8000/api/email/suppress \
  -F "email=bounced@example.com" \
  -F "reason=bounce"
```

---

## Monitoring

### Check Worker Status
Check app logs:
```
Starting email worker on application startup
Email worker started
```

### View Failing Emails
In database:
```sql
SELECT recipient, error_message, attempt 
FROM email_logs 
WHERE status = 'failed' 
ORDER BY created_at DESC 
LIMIT 10;
```

### Check Sender Health
```bash
curl http://localhost:8000/api/email/senders
```

Shows health_status: healthy, warning, failed, untested

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| No emails being sent | Check worker logs, verify SMTP sender is production_active |
| Connection test fails | Verify credentials, check SMTP port/encryption |
| High failure rate | Check error messages in logs, consider bounced emails |
| Exceeding rate limits | Adjust hourly_limit/daily_limit per sender |
| Sender on cooldown | Wait 30 mins or manually reset via reset_sender_cooldown() |

---

## Examples

### Full Workflow
```bash
# 1. Add SMTP sender
curl -X POST http://localhost:8000/api/email/senders \
  -F "smtp_host=smtp.gmail.com" \
  -F "smtp_port=587" \
  -F "encryption_type=starttls" \
  -F "username=sender@gmail.com" \
  -F "password=app-password" \
  -F "sender_name=John Doe" \
  -F "sender_email=sender@gmail.com" \
  -F "hourly_limit=50" \
  -F "daily_limit=500"

# 2. Test it
curl -X POST http://localhost:8000/api/email/senders/1/test

# 3. Create emails from campaign 1
curl -X POST http://localhost:8000/api/outreach/campaign/1/generate

# 4. Send them
curl -X POST http://localhost:8000/api/outreach/campaign/1/send

# 5. Monitor
curl http://localhost:8000/api/outreach/campaign/1/stats
curl http://localhost:8000/api/outreach/campaign/1/logs
```

### Import Multiple SMTP Accounts
Create `senders.csv`:
```csv
smtp_host,smtp_port,encryption_type,username,password,sender_name,sender_email,hourly_limit,daily_limit
smtp.gmail.com,587,starttls,sender1@gmail.com,pass1,Sender 1,sender1@gmail.com,50,500
smtp.gmail.com,587,starttls,sender2@gmail.com,pass2,Sender 2,sender2@gmail.com,50,500
smtp.gmail.com,587,starttls,sender3@gmail.com,pass3,Sender 3,sender3@gmail.com,50,500
```

Then:
```bash
curl -X POST http://localhost:8000/api/email/senders/import \
  -F "csv_content=@senders.csv"
```

---

## Configuration

### Adjust Processing Speed
Edit `backend/email_runner.py`:
```python
# More emails per cycle
batch_size = 20  # was 10

# More worker threads
_email_executor = ThreadPoolExecutor(max_workers=5)  # was 3

# Less delay between cycles
time.sleep(1)  # was 2
```

### Retry Strategy
Edit `backend/email_queue.py` process_email():
```python
# Change backoff multiplier (default: 3^n minutes)
backoff_minutes = min(10 * (2 ** (queue.attempt_count - 1)), 480)  # Slower backoff
```

---

## Production Checklist

- [ ] Configure 3+ SMTP senders for load distribution
- [ ] Test each sender connection
- [ ] Set appropriate hourly/daily limits
- [ ] Monitor initial sends in logs
- [ ] Add bounced emails to suppression list
- [ ] Check sender health regularly
- [ ] Review error messages for patterns
- [ ] Scale gradually (start low, increase limits over time)
- [ ] Warm up new senders (slowly increase volume)
- [ ] Monitor spam complaints

---

## Common Patterns

### Send Welcome Series
```python
# Create campaign, generate 1 template email
# Schedule for all new leads automatically
# Monitor opens/clicks if integrated
```

### A/B Test Subject Lines
```python
# Generate variant A: "Partnership Opportunity for {name}"
# Generate variant B: "Quick Question About {industry}"
# Track send stats by variant
```

### Respect Rate Limits
```bash
# Calculate based on SMTP provider limits
# Gmail: ~100-500/hour per domain
# SendGrid: 100k/day
# AWS SES: varies by account

# Conservative settings:
hourly_limit=50
daily_limit=500
```

---

## Support

For detailed documentation, see:
- `EMAIL_SENDING_GUIDE.md` - Complete reference
- `IMPLEMENTATION_SUMMARY_EMAIL.md` - What was fixed and implemented

For issues:
- Check app logs: `INFO: Email worker started`
- Verify database has email tables
- Test SMTP connection manually
- Review error messages in email_logs table
