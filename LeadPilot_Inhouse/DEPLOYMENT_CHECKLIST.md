# Email Infrastructure - Deployment Checklist

Complete checklist for deploying the LeadPilot Email Infrastructure to production.

---

## PRE-DEPLOYMENT VERIFICATION

### Code Review
- [ ] All 6 backend modules created and tested
- [ ] 25+ API routes added to app.py
- [ ] UI templates updated (settings.html, outreach.html)
- [ ] Database migrations run successfully
- [ ] All imports work without errors

### Testing
- [ ] Run verification script: `python verify_email_system.py`
- [ ] Confirm all 6 checks pass
- [ ] Run test suite: `pytest tests/test_email_service.py::TestEmailModels -v`
- [ ] Run API tests: `pytest tests/test_email_service.py -v`
- [ ] Manual API testing via curl or Postman

### Documentation
- [ ] Read QUICKSTART_EMAIL.md
- [ ] Review EMAIL_INFRASTRUCTURE.md
- [ ] Check IMPLEMENTATION_SUMMARY.md
- [ ] Review this checklist

### Environment
- [ ] Python 3.8+ installed
- [ ] Virtual environment activated
- [ ] All dependencies installed (pip install -r requirements.txt)
- [ ] Database accessible (SQLite or PostgreSQL)

---

## PRE-DEPLOYMENT CONFIGURATION

### Encryption Key
- [ ] Set `LEADPILOT_ENCRYPTION_KEY` in `.env` file
  ```bash
  LEADPILOT_ENCRYPTION_KEY=your-fernet-key-here
  ```
  Or let it auto-generate and copy the key printed to logs
- [ ] Store key securely (never commit to git)
- [ ] Backup encryption key in secure location

### Database
- [ ] Database created: `createdb leadpilot` (PostgreSQL)
  Or verify SQLite at `data/leadpilot.db`
- [ ] Tables created by running app once
- [ ] Database user has full permissions
- [ ] Database backup prepared

### Backup
- [ ] Backup existing database before deployment
- [ ] Backup `.env` file
- [ ] Save encryption key separately

---

## DEPLOYMENT STEPS

### Step 1: Deploy Code
- [ ] Pull latest code to production
- [ ] Install dependencies: `pip install -r requirements.txt`
- [ ] Run database migrations if any
- [ ] Restart application server

### Step 2: Verify Deployment
```bash
python verify_email_system.py
```
- [ ] All 6 checks pass
- [ ] No import errors
- [ ] Database connected
- [ ] API responding

### Step 3: Test API Endpoints
```bash
# Test senders endpoint
curl http://localhost:8000/api/email/senders

# Test campaigns endpoint
curl http://localhost:8000/api/email/campaigns

# Test queue status
curl http://localhost:8000/api/email/queue/status?campaign_id=1
```
- [ ] All endpoints return 200 status
- [ ] Response format is JSON
- [ ] No error messages

### Step 4: Add SMTP Accounts
- [ ] Add first test SMTP account
- [ ] Test connection succeeds
- [ ] Set `production_active=true`
- [ ] Verify in account list

### Step 5: Test Email Sending
- [ ] Create test campaign
- [ ] Schedule with test leads
- [ ] Start campaign
- [ ] Run queue processor: `POST /api/email/queue/process`
- [ ] Verify test emails received
- [ ] Check email_logs table for records
- [ ] Stop campaign

### Step 6: Monitor Queue Processor
- [ ] Set up periodic execution of queue processor
  - Every 1-5 minutes: `POST /api/email/queue/process`
  - Every 5-10 minutes: `POST /api/email/queue/process-retries`
- [ ] Via cron job:
  ```bash
  # /etc/cron.d/leadpilot-email
  * * * * * curl -X POST http://localhost:8000/api/email/queue/process
  */5 * * * * curl -X POST http://localhost:8000/api/email/queue/process-retries
  ```
- [ ] Via systemd timer
- [ ] Via cloud function/lambda
- [ ] Choose and implement one method

---

## POST-DEPLOYMENT VERIFICATION

### Application Health
- [ ] Application starts without errors
- [ ] No startup warnings in logs
- [ ] API responding to requests
- [ ] Database connections established

### SMTP Functionality
- [ ] Send test email works
- [ ] SMTP account test passes
- [ ] Connection errors handled gracefully
- [ ] Logs show correct SMTP interactions

### Campaign Functionality
- [ ] Create campaign works
- [ ] Schedule campaign works
- [ ] Start/pause/resume/stop work
- [ ] Campaign stats accurate

### Queue Processing
- [ ] Queue processor runs successfully
- [ ] Retry processor runs successfully
- [ ] Emails marked as sent in database
- [ ] Email logs created for each send
- [ ] Suppression list works

### Monitoring
- [ ] Check queue status endpoint
- [ ] Review email_logs table
- [ ] Check sender health_status
- [ ] Monitor error rates

---

## PRODUCTION TUNING

### Performance
- [ ] Set appropriate batch sizes
  ```bash
  EMAIL_QUEUE_BATCH_SIZE=10
  EMAIL_RETRY_BATCH_SIZE=5
  ```
- [ ] Configure retry backoff times if needed
- [ ] Set appropriate rate limits per sender

### Rate Limiting
- [ ] Configure per SMTP provider:
  - **Gmail**: hourly_limit=80, daily_limit=500
  - **Outlook**: hourly_limit=100, daily_limit=1000
  - **High-volume**: hourly_limit=300, daily_limit=5000
- [ ] Test rate limit enforcement
- [ ] Verify cooldown after threshold

### Logging
- [ ] Configure log level (DEBUG, INFO, WARNING)
- [ ] Set up log rotation
- [ ] Monitor log files for errors
- [ ] Archive old logs

### Backup & Recovery
- [ ] Database backup schedule set
- [ ] Encryption key backed up securely
- [ ] Test restore procedure
- [ ] Document recovery steps

---

## MONITORING & MAINTENANCE

### Daily Checks
- [ ] Queue status healthy (not growing indefinitely)
- [ ] Sender health_status not "failed"
- [ ] Error rates within acceptable range
- [ ] No SMTP credential errors

### Weekly Checks
- [ ] Review email statistics
- [ ] Check bounce rates
- [ ] Analyze delivery success rate
- [ ] Monitor sender performance

### Monthly Checks
- [ ] Review and optimize rate limits
- [ ] Archive old email logs
- [ ] Test disaster recovery
- [ ] Review security logs

### Troubleshooting
- [ ] Keep troubleshooting guide handy (EMAIL_INFRASTRUCTURE.md)
- [ ] Monitor error logs regularly
- [ ] Test SMTP connections periodically
- [ ] Keep sender credentials up-to-date

---

## ROLLBACK PLAN

If issues occur after deployment:

### Immediate Actions
- [ ] Stop queue processor (stop sending new emails)
- [ ] Stop all campaigns (pause existing campaigns)
- [ ] Investigate root cause
- [ ] Review recent logs

### Partial Rollback
- [ ] Disable problematic SMTP account
- [ ] Remove failing leads from queue
- [ ] Adjust rate limits if too aggressive
- [ ] Restart application

### Full Rollback
- [ ] Stop application
- [ ] Restore database from backup
- [ ] Restore `.env` from backup
- [ ] Revert code to previous version
- [ ] Restart application
- [ ] Verify on old version
- [ ] Investigate issue before retry

---

## STAFF TRAINING

### For Operations Team
- [ ] How to add SMTP accounts
- [ ] How to test SMTP connections
- [ ] How to create campaigns
- [ ] How to monitor queue status
- [ ] How to handle errors
- [ ] How to escalate issues

### For Development Team
- [ ] How the email system works
- [ ] Code structure and modules
- [ ] Database schema
- [ ] API endpoints
- [ ] Common issues and fixes
- [ ] How to add features

### Documentation Provided
- [ ] EMAIL_INFRASTRUCTURE.md - Full reference
- [ ] QUICKSTART_EMAIL.md - Quick start guide
- [ ] This checklist
- [ ] Troubleshooting guide (in EMAIL_INFRASTRUCTURE.md)

---

## SIGN-OFF

### Pre-Deployment Review
- **Reviewer**: ________________________
- **Date**: __________________________
- **Approved**: [ ] Yes [ ] No
- **Comments**: _____________________

### Post-Deployment Verification
- **Verifier**: ________________________
- **Date**: __________________________
- **Status**: [ ] ✓ Passed [ ] ✗ Failed
- **Issues**: ________________________

### Production Sign-Off
- **Authorized By**: __________________
- **Date**: __________________________
- **Environment**: [ ] Dev [ ] Staging [ ] Production
- **Go/No-Go**: [ ] GO [ ] NO-GO

---

## INCIDENT RESPONSE

### If Production Issue Occurs

1. **Alert Phase** (< 5 min)
   - [ ] Identify issue
   - [ ] Page on-call engineer
   - [ ] Stop queue processor
   - [ ] Assess impact

2. **Investigation Phase** (5-30 min)
   - [ ] Review logs
   - [ ] Check SMTP connections
   - [ ] Review recent changes
   - [ ] Identify root cause

3. **Mitigation Phase** (30-60 min)
   - [ ] Stop campaigns if needed
   - [ ] Disable problematic account
   - [ ] Roll back if necessary
   - [ ] Apply fix

4. **Resolution Phase** (60+ min)
   - [ ] Resume operations
   - [ ] Monitor closely
   - [ ] Update status page
   - [ ] Document incident

5. **Post-Incident** (next business day)
   - [ ] Root cause analysis
   - [ ] Preventive measures
   - [ ] Update documentation
   - [ ] Team debriefing

---

## APPENDIX: Commands Reference

### Verification
```bash
python verify_email_system.py
```

### Testing
```bash
pytest tests/test_email_service.py -v
```

### Database Check
```bash
sqlite3 data/leadpilot.db "SELECT COUNT(*) FROM email_senders;"
```

### Manual Queue Processing
```bash
curl -X POST http://localhost:8000/api/email/queue/process
curl -X POST http://localhost:8000/api/email/queue/process-retries
```

### Add Test Account (cURL)
```bash
curl -X POST http://localhost:8000/api/email/senders \
  -H "Content-Type: application/json" \
  -d '{
    "smtp_host": "smtp.gmail.com",
    "smtp_port": 587,
    "encryption_type": "starttls",
    "username": "test@gmail.com",
    "password": "app-password",
    "sender_name": "Test",
    "sender_email": "test@example.com",
    "hourly_limit": 50,
    "daily_limit": 500,
    "priority": 100
  }'
```

### Check Sender Health
```bash
sqlite3 data/leadpilot.db \
  "SELECT id, sender_email, health_status, total_sent, total_failed FROM email_senders;"
```

### Review Delivery Logs
```bash
sqlite3 data/leadpilot.db \
  "SELECT recipient, status, error_message FROM email_logs LIMIT 20;"
```

---

**Version**: 1.0
**Last Updated**: 2024-01-15
**Status**: Production Ready
