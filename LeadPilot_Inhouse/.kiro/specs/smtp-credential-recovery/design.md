# SMTP Credential Recovery – Design

## Hypothesized Root Cause

When an SMTP sender's password is encrypted during creation, it is encrypted with the current `LEADPILOT_ENCRYPTION_KEY` from the `.env` file. If the encryption key changes after the credential is stored (or if the database is restored to a different environment), the stored encrypted token cannot be decrypted by the new key.

**Why This Happens:**
1. Encryption key in `.env` was changed (intentionally or accidentally)
2. Credentials were created with a temporary/mismatched key
3. Database restored from backup in environment with different key
4. No mechanism existed to allow users to re-enter passwords when decryption failed

**Current Behavior:**
- Sender marked as `credentials_invalid` when decryption fails
- Sender permanently excluded from round-robin selection
- No recovery path for user (no password update mechanism)
- Error message does not guide user to reconfigure credentials
- Campaigns remain stuck in queue indefinitely

## Bug Details

**Issue:** SMTP senders with encrypted passwords that cannot be decrypted are permanently unusable.

**Manifestation:**
```
No eligible senders: No healthy SMTP senders available:
- amanwebcoir@gmail.com: Invalid credentials (password decryption failed)
```

**Impact:**
- Cannot send emails
- Campaigns stuck in queue
- No recovery without direct database manipulation

**Affected Components:**
- Email round-robin sender selection
- Campaign execution
- Email queue processing

## Expected Behavior

The application should provide users with a safe, secure way to recover from credential encryption failures:

1. When a sender cannot decrypt its credentials, mark it as `credentials_invalid`
2. Provide UI feedback indicating the credential needs to be reconfigured
3. Allow user to call a secure endpoint to re-enter the SMTP password
4. Test the new password via SMTP connection before persisting
5. Encrypt new password with current key
6. Reset sender to `healthy` status once recovered
7. Resume campaign execution using recovered sender

---

## Overview

The SMTP credential recovery workflow consists of three main components:

1. **Early Credential Validation** - Check passwords can be decrypted before send attempt
2. **Credential Update Endpoint** - Allow users to safely re-enter passwords
3. **Failure Classification** - Distinguish permanent (credential) failures from temporary (network) failures

**Solution Strategy:**
- Provide a **credential update endpoint** that allows users to re-enter passwords
- **Test SMTP connection** before persisting the new encrypted password
- **Validate credentials early** (before send attempt) using `validate_sender_credentials()`
- **Distinguish permanent failures** (credential issues) from temporary failures (network) using keyword detection
- **Preserve all data** - campaigns, leads, email history untouched
- **Diagnostic tools** - verify encryption roundtrip and credential recovery

---

## Fix Implementation

The fix consists of four main implementation areas, all of which are **already implemented** in the codebase:

### 1. Early Credential Validation

**File:** `backend/email_sender.py`

**Function:** `validate_sender_credentials(sender_id: int) → (bool, str)`

**Implementation:**
- Attempts to decrypt the sender's encrypted password before any SMTP attempt
- Returns `(False, error_message)` if decryption fails
- Marks sender as `credentials_invalid` if decryption fails
- Prevents email send with bad credentials

**Code Pattern:**
```python
def validate_sender_credentials(sender_id: int) -> Tuple[bool, str]:
    with Session() as s:
        sender = s.get(EmailSender, sender_id)
        decrypted_pwd = decrypt_key(sender.encrypted_password)
        if not decrypted_pwd:
            return False, "Password could not be decrypted..."
        return True, ""
```

### 2. Credential Update Endpoint

**File:** `app.py`

**Endpoint:** `POST /api/email/senders/{sender_id}/update-password`

**Implementation:**
- Receives new plaintext password from user
- Tests SMTP connection with new password (before persisting)
- If test succeeds: encrypts with current key, stores, resets sender to `healthy`
- If test fails: returns error, leaves sender as-is

**Code Pattern:**
```python
@app.post("/api/email/senders/{sender_id}/update-password")
async def update_sender_password(sender_id: int, request: Request):
    form = await request.form()
    new_password = str(form.get("password") or "").strip()
    
    # Test connection first
    test_ok, test_error = test_smtp_connection(
        sender.smtp_host, sender.smtp_port, 
        sender.encryption_type, sender.username, new_password
    )
    if not test_ok:
        return {"error": f"Connection test failed: {test_error}"}
    
    # Encrypt and save
    encrypted_pwd = encrypt_key(new_password)
    sender.encrypted_password = encrypted_pwd
    sender.health_status = "healthy"
    s.commit()
```

### 3. Permanent vs Temporary Failure Detection

**File:** `backend/email_queue.py`

**Function:** `process_email(email_data: dict) → (bool, str)`

**Implementation:**
- Uses keyword detection to identify permanent (credential) failures
- Permanent failures: no retry scheduled, sender marked `credentials_invalid`
- Temporary failures: exponential backoff retry scheduled

**Code Pattern:**
```python
def process_email(email_data: dict) -> Tuple[bool, str]:
    success, response = send_email_via_sender(sender, recipient, subject, body)
    
    if not success:
        is_permanent_failure = any([
            "decryption failed" in response.lower(),
            "corrupted or unrecoverable" in response.lower(),
            "invalid credentials" in response.lower(),
        ])
        
        if is_permanent_failure:
            queue.status = "failed"  # No retry
            mark_sender_credentials_invalid(sender.id)
        else:
            queue.status = "retry_scheduled"  # Schedule backoff
            queue.retry_at = now + timedelta(minutes=5)
```

### 4. Sender Selection Filtering

**File:** `backend/email_sender.py`

**Function:** `get_next_eligible_sender() → (EmailSender | None, str)`

**Implementation:**
- Filters eligible senders to only `health_status == "healthy"`
- Excludes `credentials_invalid`, `failed`, `warning`, `untested` statuses
- Returns helpful error message listing ineligible senders

**Code Pattern:**
```python
def get_next_eligible_sender() -> Tuple[EmailSender | None, str]:
    eligible = s.query(EmailSender).filter(
        EmailSender.enabled == True,
        EmailSender.production_active == True,
        EmailSender.health_status == "healthy",  # ONLY healthy
    ).all()
    
    if not eligible:
        # Build helpful error message listing reasons
        return None, "No healthy SMTP senders available:\n" + "\n".join(reasons)
```

---

## Architecture

### Component Overview

```
┌─────────────────────────────────────────────────────────────────┐
│                    LeadPilot Application                        │
├─────────────────────────────────────────────────────────────────┤
│                                                                 │
│  ┌──────────────────┐         ┌──────────────────┐             │
│  │  API Endpoints   │         │  Email Sender    │             │
│  │                  │◄────────┤  Selection       │             │
│  │ /api/email/      │         │                  │             │
│  │ senders/{id}/    │         ├─ Validate Early  │             │
│  │ update-password  │         ├─ Check Health    │             │
│  └──────────────────┘         ├─ Exclude Invalid │             │
│          │                    └──────────────────┘             │
│          │                                                      │
│          ▼                                                      │
│  ┌──────────────────────────────────────────┐                 │
│  │      Encryption Service (security.py)    │                 │
│  │                                          │                 │
│  │  - encrypt_key(plaintext)                │                 │
│  │  - decrypt_key(token)                    │                 │
│  │  - validate_encryption_on_startup()      │                 │
│  │  - Uses Fernet symmetric encryption      │                 │
│  │  - Key from LEADPILOT_ENCRYPTION_KEY    │                 │
│  └──────────────────────────────────────────┘                 │
│          │                                                      │
│          ▼                                                      │
│  ┌──────────────────────────────────────────┐                 │
│  │     Email Models (email_models.py)       │                 │
│  │                                          │                 │
│  │  - EmailSender (encrypted_password)      │                 │
│  │    - health_status (healthy, warning,    │                 │
│  │      failed, credentials_invalid,       │                 │
│  │      untested)                          │                 │
│  │    - last_test_error, last_test_at      │                 │
│  │                                          │                 │
│  │  - EmailQueue (retry_at, status)        │                 │
│  │  - EmailLog (error_message)              │                 │
│  └──────────────────────────────────────────┘                 │
│          │                                                      │
│          ▼                                                      │
│  ┌──────────────────────────────────────────┐                 │
│  │          SQLite Database                 │                 │
│  │                                          │                 │
│  │  - email_senders table                   │                 │
│  │  - email_queue table                     │                 │
│  │  - email_logs table                      │                 │
│  └──────────────────────────────────────────┘                 │
│                                                                 │
└─────────────────────────────────────────────────────────────────┘
```

---

## Key Design Decisions

### 1. Credential Update Endpoint

**Endpoint:** `POST /api/email/senders/{sender_id}/update-password`

**Workflow:**
1. Receive new plaintext password from user
2. Test SMTP connection with new password (before encrypting/saving)
3. If test succeeds:
   - Encrypt new password with current `LEADPILOT_ENCRYPTION_KEY`
   - Update `encrypted_password` in database
   - Set `health_status = "healthy"`
   - Clear `last_test_error`
   - Return success
4. If test fails:
   - Return error message (don't save)
   - Leave sender in `credentials_invalid` status

**Response:**
```json
// Success
{ "ok": true, "message": "Password updated successfully" }

// Failure
{ "error": "Connection test failed: SMTP auth failed" }
```

### 2. Early Credential Validation

**Function:** `validate_sender_credentials(sender_id: int) → (is_valid: bool, error_msg: str)`

**Purpose:** Check that credentials can be decrypted before attempting to send email.

**Timing:** Called in `send_email_via_sender()` before SMTP connection attempt.

**Behavior:**
- Attempts to decrypt `sender.encrypted_password`
- If decryption fails: returns `(False, error_message)` and marks sender `credentials_invalid`
- If decryption succeeds but password is empty: returns `(False, "empty password")`
- If decryption succeeds: returns `(True, "")`

### 3. Sender Selection Filtering

**Function:** `get_next_eligible_sender() → (sender: EmailSender | None, error_msg: str)`

**Filter Logic:**
```python
eligible = s.query(EmailSender).filter(
    EmailSender.enabled == True,
    EmailSender.production_active == True,
    EmailSender.health_status == "healthy",  # ONLY healthy
).all()
```

**Excluded Status Values:**
- `credentials_invalid` ← Permanent credential failure (requires user action)
- `failed` ← Exhausted max retries on temporary failures
- `warning` ← Multiple temporary failures (may still be used if no other options)
- `untested` ← Never been tested

**Helpful Error Message:**
```
No healthy SMTP senders available:
- sender1@gmail.com: Invalid credentials (password decryption failed)
- sender2@gmail.com: On warning status (repeated failures)
- sender3@gmail.com: On cooldown (15 min remaining)
```

### 4. Permanent vs Temporary Failure Detection

**Location:** `process_email()` in `email_queue.py`

**Detection Logic:**
```python
is_permanent_failure = any([
    "decryption failed" in response.lower(),
    "corrupted or unrecoverable" in response.lower(),
    "password decryption failed" in response.lower(),
    "invalid credentials" in response.lower(),
])
```

**Permanent Failure Handling:**
- Set email status to `failed` (no `retry_scheduled`)
- Do NOT schedule exponential backoff retry
- Mark sender as `credentials_invalid`
- Increment campaign `failed_count`
- Log with `[PERMANENT FAILURE]` marker

**Temporary Failure Handling:**
- Schedule retry with exponential backoff (5m → 15m → 45m → 2h → 6h)
- After 3+ failures, transition sender from `healthy` → `warning`
- After max_attempts, mark email as permanently failed
- Log with retry information

### 5. Health Status State Machine

```
                    ┌─────────────┐
                    │   untested  │
                    └──────┬──────┘
                           │ connection_verified=true
                           ▼
                    ┌─────────────┐
              ┌────►│   healthy   │◄────┐
              │     └──────┬──────┘      │
              │            │            │
              │      3+ temp failures   reconfigured
              │            │            password
              │            ▼            │
              │     ┌─────────────┐     │
              │     │   warning   │     │
              │     └──────┬──────┘     │
              │            │            │
              │      max_attempts       │
              │            │            │
              │            ▼            │
              │     ┌──────────────────┐│
              └─────│ credentials_      ├┘
                    │ invalid          │
                    │ (requires user   │
                    │  action to       │
                    │  recover)        │
                    └──────────────────┘
```

**Status Transitions:**
- `untested` → `healthy` (after successful connection test)
- `healthy` → `warning` (after 3+ temporary send failures)
- `warning` / `healthy` → `credentials_invalid` (password decryption fails)
- `credentials_invalid` → `healthy` (user re-enters password via update endpoint)

---

## Data Models

### EmailSender Changes

**New Status Value:**
- `credentials_invalid` - Password cannot be decrypted with current encryption key; requires user to re-enter password

**Fields Used:**
- `encrypted_password` - Fernet-encrypted password token (gAAAAAA... format)
- `health_status` - Current state (untested, healthy, warning, failed, credentials_invalid)
- `last_test_at` - Last validation timestamp
- `last_test_success` - Boolean flag from last test
- `last_test_error` - Error message from last test (truncated to 500 chars)

### EmailQueue Changes

**No schema changes.** Existing fields:
- `status` - pending, processing, sent, failed, cancelled, retry_scheduled
- `retry_at` - When to retry (NULL for no retry, set for exponential backoff)
- `attempt_count` - Current attempt number
- `max_attempts` - Maximum attempts (default 5)

### EmailLog Changes

**No schema changes.** Error messages in `error_message` field will include:
- `[PERMANENT FAILURE - Credentials need reconfiguration]` for credential issues
- Standard message for temporary failures

---

## Encryption System

**No changes to encryption implementation.** Existing system verified:

**Encryption Method:** Fernet symmetric encryption (cryptography library)

**Key Source:** `LEADPILOT_ENCRYPTION_KEY` from `.env` file

**Key Format:** 44-character URL-safe base64-encoded string

**Key Validation:** Performed on startup via `validate_encryption_on_startup()`
- Checks key length (must be 44 chars)
- Checks key format (valid base64)
- Performs roundtrip test (encrypt/decrypt)

**Password Storage:**
- Plaintext password received from user
- Encrypted once with `encrypt_key()` → Fernet token
- Stored in database as token string
- Retrieved and decrypted with `decrypt_key()` on use

**No double-encryption:** Credentials encrypted exactly once at creation/update time.

---

## Error Handling

### Credential Update Endpoint Errors

| Error | Cause | Response |
|-------|-------|----------|
| Sender not found | Invalid sender_id | 404 Sender not found |
| Password required | Empty password field | 400 Password required |
| Connection test failed | SMTP server rejects credentials | 400 Connection test failed: [reason] |
| Database error | Unexpected DB issue | 500 (generic error) |

### Encryption Key Errors

| Error | Cause | Response |
|-------|-------|----------|
| Key not set | LEADPILOT_ENCRYPTION_KEY missing | Startup error (fatal) |
| Key invalid format | Not 44 chars or not valid base64 | Startup error (fatal) |
| Decryption fails | Token encrypted with different key | Graceful: return empty string, log warning |

### Send Attempt Errors

| Error | Cause | Action |
|-------|-------|--------|
| Credential decryption fails | InvalidToken exception | Mark permanent failure, set sender `credentials_invalid`, no retry |
| SMTP auth fails | Invalid credentials at SMTP | Mark permanent failure, set sender `credentials_invalid`, no retry |
| SMTP connection timeout | Network issue | Mark temporary failure, schedule retry with backoff |
| Rate limit reached | Too many sends from sender | Mark temporary failure, schedule retry with backoff |

---

## Implementation Files

### Modified Files

1. **backend/security.py** (no changes needed)
   - Encryption system already properly implemented
   - Validates key on startup
   - Handles graceful decryption failures

2. **backend/email_models.py** (no changes needed)
   - `EmailSender.health_status` already supports `credentials_invalid` value
   - All required fields already present

3. **backend/email_sender.py**
   - ✅ Already has `validate_sender_credentials()` function
   - ✅ Already has `mark_sender_credentials_invalid()` function
   - ✅ `get_next_eligible_sender()` already filters for `health_status == "healthy"`
   - ✅ `send_email_via_sender()` already validates credentials early

4. **backend/email_queue.py**
   - ✅ `process_email()` already distinguishes permanent vs temporary failures
   - ✅ Already detects credential failure keywords
   - ✅ Permanent failures marked as failed with no retry

5. **app.py**
   - ✅ `POST /api/email/senders/{sender_id}/update-password` endpoint already implemented
   - ✅ Tests SMTP connection before saving
   - ✅ Encrypts password with current key
   - ✅ Resets sender to `healthy` status

6. **backend/email_manager.py** (no changes needed)
   - Existing `create_sender()` already encrypts with `encrypt_key()`
   - `update_sender()` already handles settings updates

---

## Testing Strategy

### Unit Tests

**Test File:** `tests/test_smtp_credential_fix.py`

**Coverage:**

1. **Encryption Roundtrip**
   - Encrypt plaintext → Decrypt → Compare
   - Verify new passwords encrypt/decrypt correctly

2. **Credential Validation**
   - Valid encrypted password → `validate_sender_credentials()` returns `(True, "")`
   - Invalid/corrupted password → `validate_sender_credentials()` returns `(False, error_msg)`

3. **Sender Selection**
   - Healthy sender included in `get_next_eligible_sender()`
   - `credentials_invalid` sender excluded from selection
   - Error message lists reasons why senders are ineligible

4. **Health Status Transitions**
   - `credentials_invalid` → `healthy` after password update
   - Other status transitions preserved

5. **Failure Detection**
   - Permanent failure keywords detected correctly
   - Temporary failures not marked as permanent
   - No retry scheduled for permanent failures

### Integration Tests

1. **End-to-End Credential Recovery**
   - Create sender with valid credentials
   - Corrupt password in database (simulate encryption key mismatch)
   - Verify sender marked `credentials_invalid`
   - Call `POST /api/email/senders/{id}/update-password` with new password
   - Verify sender returns to `healthy` status
   - Verify new password can be decrypted
   - Verify sender can send email

2. **Campaign Continuation**
   - Create campaign with credential-failed sender
   - Update sender password
   - Verify campaign can progress
   - Verify queued emails send successfully

3. **Multi-Sender Failover**
   - Create 2 senders: one invalid, one healthy
   - Verify invalid sender excluded from round-robin
   - Verify only healthy sender selected
   - Verify emails send via healthy sender
   - Update invalid sender password
   - Verify both senders now usable

4. **Encryption Key Validation**
   - Verify key validated on startup
   - Verify roundtrip works
   - Verify invalid key rejected

### Regression Tests

1. **Data Preservation**
   - Campaign records unchanged after credential update
   - Email logs preserved
   - Delivery history intact
   - Lead data unchanged

2. **Multi-Account Functionality**
   - Round-robin rotation still works
   - Priority ordering respected
   - Rate limits enforced
   - Cooldown periods respected

3. **Backward Compatibility**
   - New credentials created with current key work
   - Existing code paths unchanged
   - No breaking API changes

---

## Verification Checklist

**Before declaring fixed:**

- [ ] Encryption key validated on startup
- [ ] Encryption roundtrip test passes
- [ ] Database credentials can be recovered (new password → decrypt → plaintext)
- [ ] Sender credential update endpoint works
- [ ] SMTP connection test before save prevents invalid credentials
- [ ] Credential validation fails gracefully for corrupted tokens
- [ ] Sender marked `credentials_invalid` when decryption fails
- [ ] Corrupted sender excluded from round-robin selection
- [ ] Error message lists ineligible senders and reasons
- [ ] Campaigns can continue after credential recovery
- [ ] Multi-sender failover still works
- [ ] Email history preserved
- [ ] No data loss on credential update
- [ ] All existing functionality unaffected
