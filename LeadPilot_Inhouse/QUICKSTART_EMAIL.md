# Email Infrastructure Quick Start Guide

Get the email system running in 5 minutes.

## Step 1: Verify Installation (1 minute)

```bash
cd LeadPilot_Inhouse
python verify_email_system.py
```

Expected output:
```
✓ All verification checks PASSED
✓ ALL 6 COMPONENTS WORKING
Email infrastructure is production-ready!
```

## Step 2: Add SMTP Account (1 minute)

### Via UI (Easiest)
1. Go to **Settings** page
2. Click **+ Add SMTP Account**
3. Fill in SMTP details:
   - SMTP Host: `smtp.gmail.com`
   - Port: `587`
   - Encryption: `STARTTLS`
   - Username: `your-email@gmail.com`
   - Password: `your-app-specific-password` (not regular password)
   - Sender Email: `noreply@yourcompany.com`
4. Click **Test & Add Account**
5. Wait for connection test to pass
6. Account created ✓

### Via API
```bash
curl -X POST http://localhost:8000/api/email/senders \
  -H "Content-Type: application/json" \
  -d '{
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 587,
    "encryption_type": "starttls",
    "username": "your-email@gmail.com",
    "password": "app-password",
    "sender_name": "Your Company",
    "sender_email": "noreply@yourcompany.com",
    "hourly_limit": 100,
    "daily_limit": 1000,
    "priority": 100
  }'
```

### Via CSV Bulk Import
1. Go to **Settings** page
2. Click **📥 Import from CSV**
3. Paste CSV:
```
smtp_host,smtp_port,encryption_type,username,password,sender_name,sender_email,hourly_limit,daily_limit
smtp.gmail.com,587,starttls,account1@gmail.com,pass123,Company1,noreply1@company.com,100,1000
smtp.outlook.com,587,starttls,account2@outlook.com,pass456,Company2,noreply2@company.com,100,1000
```
4. Click **Import Accounts**
5. Done ✓

## Step 3: Create Email Campaign (1 minute)

### Via UI
1. Go to **Outreach** page
2. Scroll to **Email Campaign Manager**
3. Click **+ Create Campaign**
4. Fill in:
   - Campaign Name: `Spring Outreach 2024`
   - Subject: `Quick tip for your business`
   - Body: `Hi there, we noticed...`
5. Click **Create**
6. Campaign ready ✓

### Via API
```bash
curl -X POST http://localhost:8000/api/email/campaigns \
  -H "Content-Type: application/json" \
  -d '{
    "name": "Spring Outreach 2024",
    "subject": "Quick tip for your business",
    "body": "Hi there, we noticed..."
  }'
```

## Step 4: Schedule Campaign with Leads (1 minute)

### Via API
```bash
# Get lead IDs with emails
curl http://localhost:8000/api/leads | grep -o '"id":[0-9]*' 

# Schedule campaign with those leads
curl -X POST http://localhost:8000/api/email/campaigns/1/schedule \
  -H "Content-Type: application/json" \
  -d '{"lead_ids": [1, 2, 3, 4, 5]}'
```

## Step 5: Start Sending (< 1 minute)

### Via API
```bash
# Start campaign
curl -X POST http://localhost:8000/api/email/campaigns/1/start

# Process pending emails
curl -X POST http://localhost:8000/api/email/queue/process

# Check status
curl "http://localhost:8000/api/email/queue/status?campaign_id=1"
```

Expected response:
```json
{
  "total": 5,
  "pending": 0,
  "sent": 5,
  "failed": 0,
  "retry_scheduled": 0
}
```

## Done! ✓

Your email system is now live. Continue with:

### Monitor Queue Regularly
```bash
# Run every 1-5 minutes
curl -X POST http://localhost:8000/api/email/queue/process
curl -X POST http://localhost:8000/api/email/queue/process-retries
```

### View Sender Status
```bash
curl http://localhost:8000/api/email/senders
```

### Check Campaign Stats
```bash
curl "http://localhost:8000/api/email/campaigns/1"
```

---

## Common Tasks

### Add More Senders
UI: Settings → + Add SMTP Account
API: `POST /api/email/senders`

### Test Sender Connection
UI: Settings → Account List → Test
API: `POST /api/email/senders/{id}/test`

### Pause/Resume Campaign
UI: Outreach → Campaign → Pause/Resume
API: `POST /api/email/campaigns/{id}/pause` or `resume`

### Stop Campaign
UI: Outreach → Campaign → Stop
API: `POST /api/email/campaigns/{id}/stop`

### Add Email to Suppression List
API: `POST /api/email/suppress`
```bash
curl -X POST http://localhost:8000/api/email/suppress \
  -H "Content-Type: application/json" \
  -d '{
    "email": "bounce@example.com",
    "reason": "hard_bounce"
  }'
```

### View Delivery Logs
```bash
# SQL query
sqlite3 data/leadpilot.db \
  "SELECT recipient, status, error_message FROM email_logs LIMIT 20;"
```

---

## Tips & Tricks

### Gmail Setup
1. Enable 2-Step Verification
2. Create App Password: https://myaccount.google.com/apppasswords
3. Use app password in SMTP account (not regular password)
4. Recommended: hourly_limit=80, daily_limit=500

### Outlook Setup
1. Use your email and regular password
2. SMTP: `smtp-mail.outlook.com:587` with STARTTLS
3. Recommended: hourly_limit=100, daily_limit=1000

### Rate Limiting
- Conservative: 50 email/hour, 500/day
- Moderate: 100 email/hour, 1000/day
- Aggressive: 300+ email/hour, 5000+/day (high-volume)

### Monitoring
- Check `/api/email/queue/status` for queue depth
- Monitor `/api/email/senders` for sender health
- Review `email_logs` table for delivery issues

---

## Troubleshooting

### "No eligible senders"
- Check SMTP account is enabled: Settings → Account → Status
- Check `production_active=true`: Only active senders used
- Check health_status is "healthy": Test connection if "untested"
- Check cooldown: Sender in cooldown after repeated failures

### "SMTP Connection failed"
- For Gmail: Use app-specific password, not regular password
- For Outlook: Use `smtp-mail.outlook.com`, enable less secure apps
- Verify host, port, encryption_type are correct
- Test via Settings page → Account → Test button

### Emails not sending
- Check pending count: `GET /api/email/queue/status`
- Process queue: `POST /api/email/queue/process`
- Check campaign status is "running": Start campaign if paused
- Review `email_logs` for error messages

### High failure rate
- Check sender health: Settings → Account → Health
- Review rate limits: Not exceeding hourly/daily limits
- Check SMTP credentials still valid: Passwords may expire
- Test sender: Settings → Account → Test

---

## Full Documentation

For complete details, see:
- **EMAIL_INFRASTRUCTURE.md** - Full reference (500+ lines)
- **IMPLEMENTATION_SUMMARY.md** - What was built
- **API Docs** - In code comments in `app.py`

## Support

- Check EMAIL_INFRASTRUCTURE.md troubleshooting section
- Review test examples in `tests/test_email_service.py`
- Run verification: `python verify_email_system.py`

---

**Status**: Ready to send emails! 🚀
