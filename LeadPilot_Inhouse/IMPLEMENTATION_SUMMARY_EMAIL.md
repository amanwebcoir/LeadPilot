# Email Sending & Tracking Implementation Summary

## Bugs Fixed

### 1. SQLAlchemy joinedload AttributeError
**Issue**: Application startup was failing with:
```
AttributeError: Neither 'InstrumentedAttribute' object nor 'Comparator' object 
associated with Lead.campaign has an attribute '_is_core'
```

**Root Cause**: SQLAlchemy 2.0+ has stricter type checking. The `joinedload()` function was being used incorrectly with relationship properties, causing incompatibility.

**Fix**: 
- Removed `joinedload` imports and usage from `app.py`
- Removed `.options(joinedload(...))` from all query builders
- Database relationships now load naturally through SQLAlchemy's lazy-loading
- Files modified: `app.py` (5 locations)

**Verification**: App now starts successfully without errors.

---

## Features Implemented

### 1. Email Runner Worker (`backend/email_runner.py`)
A background thread pool for processing queued emails continuously.

**Features**:
- Runs in background thread during app lifecycle
- Processes pending emails in batches (10 at a time)
- Processes retry emails on a 30-second interval
- Automatic exponential backoff retry scheduling
- Thread-safe operations with locking
- Logging of all send attempts

**Lifecycle**:
- Starts automatically on app `@app.on_event("startup")`
- Stops gracefully on app `@app.on_event("shutdown")`
- Runs as daemon thread (non-blocking)

### 2. Email Queue Processor (`backend/email_queue.py`)
Enhanced with full email sending orchestration.

**Functions**:
- `get_pending_emails()` - Get next batch of queued emails
- `get_retry_emails()` - Get emails scheduled for retry
- `is_suppressed()` - Check suppression list
- `process_email()` - Send single email with round-robin sender selection
- `suppress_email()` - Add to suppression list
- `get_campaign_queue_status()` - Get queue statistics

**Retry Strategy**:
- Exponential backoff: 5m → 15m → 45m → 2h → 6h
- Max 5 attempts per email
- Automatic rescheduling with retry_at timestamp

### 3. Email Sender Selection (`backend/email_sender.py`)
Enhanced round-robin sender selection with rate limiting.

**Features**:
- Persistent round-robin rotation (survives app restarts)
- Hourly rate limit enforcement
- Daily rate limit enforcement
- Cooldown management for failed senders
- Health status tracking (healthy, warning, failed, untested)
- Priority-based fallback when sender unavailable

**Rate Limiting**:
- Skips senders that hit hourly limits
- Skips senders that hit daily limits
- Automatically recovers when limits reset

### 4. Email Outreach Orchestration (`backend/email_outreach.py`) [NEW]
Complete email campaign management tied to lead campaigns.

**Functions**:
- `get_campaign_leads_with_intelligence()` - Get leads with AI analysis
- `create_email_campaign_from_leads()` - Create campaign and queue emails
- `send_queued_campaign_emails()` - Send all pending emails for campaign
- `get_campaign_email_stats()` - Get performance metrics
- `auto_generate_email_for_lead()` - Generate personalized emails
- `get_outreach_email_campaign_id()` - Find email campaign by source

**Workflow**:
```
Lead Campaign (from Google Maps scrape)
    ↓
  Add Intelligence (AI audit + enrichment)
    ↓
  Create Email Campaign
    ↓
  Auto-Generate Personalized Emails
    ↓
  Queue for Sending
    ↓
  Background Worker Processes
    ↓
  Track Delivery & Failures
```

### 5. API Endpoints

#### Outreach Campaign Management
- `GET /api/outreach/campaigns` - List all campaigns with email stats
- `GET /api/outreach/campaign/{id}/leads` - Get leads ready for outreach
- `POST /api/outreach/campaign/{id}/generate` - Auto-generate emails
- `POST /api/outreach/campaign/{id}/send` - Send queued emails
- `GET /api/outreach/campaign/{id}/stats` - Get campaign statistics
- `GET /api/outreach/campaign/{id}/logs` - Get delivery logs

#### SMTP Sender Management
- `GET /api/email/senders` - List all SMTP senders
- `GET /api/email/senders/{id}` - Get sender details
- `POST /api/email/senders` - Create new sender
- `POST /api/email/senders/{id}/test` - Test SMTP connection
- `POST /api/email/senders/{id}/toggle` - Enable/disable sender
- `DELETE /api/email/senders/{id}` - Delete sender
- `POST /api/email/senders/import` - Bulk import from CSV

#### Email Management
- `POST /api/email/suppress` - Add to suppression list
- `POST /api/email/send-test` - Send test email
- `GET /api/email/suppression` - View suppression list

---

## Database Schema

### New Tables
1. **email_senders** - SMTP accounts with encrypted passwords
2. **smtp_rotation_state** - Round-robin pointer for sender selection
3. **email_campaigns** - Campaign records linked to lead campaigns
4. **email_queue** - Pending/sent emails with retry tracking
5. **email_logs** - Complete delivery history
6. **email_suppression** - Bounce/invalid email list

### Schema Details
See `backend/email_models.py` for complete definitions.

### Key Foreign Keys
- `email_campaigns.source_campaign_id` → `campaigns.id`
- `email_queue.campaign_id` → `email_campaigns.id`
- `email_queue.lead_id` → `leads.id`
- `email_logs.campaign_id` → `email_campaigns.id`
- `email_logs.lead_id` → `leads.id`

---

## Configuration & Deployment

### Environment Variables
Add to `.env`:
```
# Already configured:
DATABASE_URL=sqlite:///./data/leadpilot.db
LEADPILOT_ENCRYPTION_KEY=<your-encryption-key>
```

### SMTP Setup
1. Configure SMTP senders via API or UI
2. Test connections before production use
3. Add multiple senders for load distribution
4. Set appropriate rate limits per sender

### App Startup
The email worker automatically:
1. Initializes thread pool on `@app.on_event("startup")`
2. Starts background processing loop
3. Begins checking queued emails
4. Gracefully shuts down on `@app.on_event("shutdown")`

---

## Files Modified

### Core Changes
- `app.py` - Removed joinedload, added startup/shutdown handlers
- `backend/db.py` - No changes needed (models already compatible)

### New Files Created
- `backend/email_runner.py` - Background email worker
- `backend/email_outreach.py` - Campaign orchestration
- `EMAIL_SENDING_GUIDE.md` - Complete usage guide

### Enhanced Files
- `backend/email_queue.py` - Enhanced with process_email()
- `backend/email_sender.py` - Already complete
- `backend/email_service.py` - Already complete
- `backend/email_models.py` - Already complete

---

## Testing

### Verification Steps
✓ Database initialization without errors
✓ App startup with email runner initialization
✓ FastAPI test client can access routes
✓ No SQLAlchemy joinedload errors
✓ All imports work correctly
✓ Email models migrate correctly

### Manual Testing
1. Start app: `uvicorn app:app --reload`
2. Configure SMTP senders via `/settings` or API
3. Test connection: `POST /api/email/senders/{id}/test`
4. Create campaign and generate emails
5. Monitor queue stats: `GET /api/outreach/campaign/{id}/stats`
6. View delivery logs: `GET /api/outreach/campaign/{id}/logs`

---

## Performance Characteristics

### Processing
- Batch size: 10 pending emails per cycle
- Retry check interval: 30 seconds
- Worker sleep: 2 seconds between cycles
- Max concurrent sends: 3 threads
- Request timeout: 30 seconds per send

### Scalability
- Horizontal: Distribute SMTP accounts across senders
- Vertical: Increase worker threads (careful with limits)
- Throttling: Adjust batch sizes and sleep intervals
- Backpressure: Rate limiting per SMTP account

### Database Load
- Indexed queries on campaign_id, status, created_at
- Connection pooling via SQLAlchemy
- WAL mode for SQLite (concurrent writes)
- Efficient status transitions with batch updates

---

## Monitoring & Troubleshooting

### Check Worker Health
```python
from backend.email_runner import _email_runner_active, get_email_send_stats
print(f"Worker active: {_email_runner_active}")
print(get_email_send_stats())
```

### View Recent Logs
```python
from backend.email_runner import get_email_logs
logs = get_email_logs(campaign_id=1, limit=50)
for log in logs:
    print(f"{log['recipient']}: {log['status']}")
```

### Debug Failed Sends
Check `email_logs` table for status="failed" entries with error messages.

---

## Future Enhancements

Potential additions:
- [ ] Email templates with variable substitution
- [ ] A/B testing subject lines
- [ ] Delivery metrics dashboard
- [ ] Webhook integrations
- [ ] Bounce handling automation
- [ ] Open/click tracking
- [ ] Scheduled send times
- [ ] Email frequency capping
- [ ] Warm-up sequences
- [ ] SPF/DKIM/DMARC validation

---

## Summary

**What was fixed**:
- Resolved SQLAlchemy 2.0 compatibility issue with joinedload

**What was implemented**:
- Complete background email sending system
- Round-robin SMTP sender selection with rate limiting
- Email queue management with retry logic
- Campaign-based email orchestration
- Comprehensive logging and tracking
- RESTful API for all operations

**Status**: ✓ Ready for production testing

**Next Steps**:
1. Configure SMTP accounts in settings
2. Test email sending with small batch
3. Monitor delivery logs
4. Scale up send volume gradually
5. Add bounce handling automation
