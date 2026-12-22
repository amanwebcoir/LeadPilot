# SMTP Credential Recovery – Implementation Tasks

## Implementation Plan: Verify, Test, and Validate Credential Recovery Workflow

The SMTP credential recovery workflow is **mostly implemented** in the codebase. This linear task sequence completes the fix by:

1. Creating comprehensive tests to validate each component
2. Creating diagnostic tools for troubleshooting
3. Creating user and developer documentation
4. Performing integration verification
5. Final validation and sign-off

---

## Overview

**Current Status:**
- ✅ Credential validation functions exist in `backend/email_sender.py`
- ✅ Credential update endpoint exists in `app.py`
- ✅ Permanent/temporary failure detection exists in `backend/email_queue.py`
- ✅ Sender selection filtering exists in `backend/email_sender.py`

**Work Required:**
- Create 5 test suites to validate all components
- Create 2 diagnostic scripts for troubleshooting
- Create 2 documentation files for users and developers
- Verify everything works end-to-end
- Final validation

**Success Criteria:**
1. All tests pass
2. Diagnostic tools successfully identify credential issues
3. Complete end-to-end recovery workflow succeeds
4. No data loss or breaking changes
5. Clear error messages guide users

---

## Tasks

### 1. Create Encryption Roundtrip Test Suite
_Requirements: 2.2, 2.3, 3.1, 3.2_

Create test file `tests/test_smtp_encryption_roundtrip.py` that verifies:

1.1 Encryption key loads from .env correctly
- [ ] Verify `LEADPILOT_ENCRYPTION_KEY` present in environment
- [ ] Verify key is 44 characters
- [ ] Verify key is valid base64 format

1.2 Fernet encryption/decryption roundtrip works
- [ ] Encrypt plaintext password
- [ ] Immediately decrypt result
- [ ] Verify decrypted matches original
- [ ] Test multiple passwords

1.3 Stored passwords are valid Fernet tokens
- [ ] Query existing sender from database
- [ ] Verify encrypted_password field starts with `gAAAAAA`
- [ ] Verify token is valid base64
- [ ] Verify token has correct version byte (0x80)

1.4 Decryption succeeds for valid tokens
- [ ] Create new sender with encrypted password
- [ ] Retrieve from database
- [ ] Decrypt successfully
- [ ] Verify plaintext matches original

1.5 Decryption fails gracefully for corrupted tokens
- [ ] Create sender with intentionally corrupted token
- [ ] Call `decrypt_key()` on corrupted token
- [ ] Verify returns empty string (graceful)
- [ ] Verify no exception thrown

### 2. Create Credential Update Endpoint Test Suite
_Requirements: 2.1, 2.2, 2.3_

Create test file `tests/test_credential_update_endpoint.py` that simulates:

2.1 Sender with invalid credentials status
- [ ] Create sender with `health_status = "credentials_invalid"`
- [ ] Verify sender cannot be selected
- [ ] Verify error message indicates credential issue

2.2 Credential update endpoint accepts new password
- [ ] Call `POST /api/email/senders/{id}/update-password`
- [ ] Provide new valid password
- [ ] Verify endpoint returns 200 OK

2.3 SMTP connection test runs before saving
- [ ] Mock SMTP connection test to fail
- [ ] Call endpoint with new password
- [ ] Verify endpoint returns 400 error
- [ ] Verify password NOT saved to database

2.4 Password persisted in database when test passes
- [ ] Mock SMTP connection test to succeed
- [ ] Call endpoint with new password
- [ ] Verify new password stored in `encrypted_password` field
- [ ] Verify password is Fernet token (starts with gAAAAAA)

2.5 New password decrypts correctly
- [ ] After successful update, retrieve sender
- [ ] Decrypt stored password
- [ ] Verify decrypted matches new password

2.6 Sender returned to healthy status
- [ ] After successful update, verify `health_status = "healthy"`
- [ ] Verify `last_test_success = True`
- [ ] Verify `last_test_error = ""`

### 3. Create Failure Detection Test Suite
_Requirements: 2.5, 2.6_

Create test file `tests/test_credential_failure_detection.py` that verifies:

3.1 Permanent failures detected by keywords
- [ ] Test "decryption failed" keyword
- [ ] Test "corrupted or unrecoverable" keyword
- [ ] Test "password decryption failed" keyword
- [ ] Test "invalid credentials" keyword
- [ ] Verify at least one keyword detected = permanent

3.2 Permanent failures not retried
- [ ] Send email with credential failure
- [ ] Verify `queue.status = "failed"` (not `retry_scheduled`)
- [ ] Verify `retry_at` is NULL
- [ ] Verify `attempt_count` not incremented

3.3 Temporary failures scheduled for retry
- [ ] Send email with network timeout error
- [ ] Verify `queue.status = "retry_scheduled"`
- [ ] Verify `retry_at` is set (5 minutes in future)
- [ ] Verify `attempt_count` incremented

3.4 Sender marked credentials_invalid on permanent failure
- [ ] Send email that fails with credential error
- [ ] Verify sender `health_status = "credentials_invalid"`
- [ ] Verify `last_test_error` contains error message

3.5 Sender not permanently marked on temporary failure
- [ ] Send email that fails with network error
- [ ] Verify sender `health_status` remains "healthy" or "warning" (not `credentials_invalid`)
- [ ] Verify temporary failures don't mark sender invalid

3.6 Error messages guide user to reconfiguration
- [ ] Verify error log contains credential failure indicator
- [ ] Verify error message mentions password needs re-entry
- [ ] Verify message indicates where to update (settings/endpoint)

### 4. Create Sender Selection Filter Test Suite
_Requirements: 2.3_

Create test file `tests/test_sender_selection_filtering.py` that verifies:

4.1 Healthy sender included in eligible list
- [ ] Create sender with `health_status = "healthy"`
- [ ] Call `get_next_eligible_sender()`
- [ ] Verify sender returned

4.2 Invalid credentials sender excluded
- [ ] Create sender with `health_status = "credentials_invalid"`
- [ ] Call `get_next_eligible_sender()`
- [ ] Verify sender NOT returned
- [ ] Verify error message mentions "Invalid credentials"

4.3 Failed sender excluded
- [ ] Create sender with `health_status = "failed"`
- [ ] Call `get_next_eligible_sender()`
- [ ] Verify sender NOT returned

4.4 Untested sender excluded
- [ ] Create sender with `health_status = "untested"`
- [ ] Call `get_next_eligible_sender()`
- [ ] Verify sender NOT returned or deprioritized

4.5 Multiple ineligible senders listed with reasons
- [ ] Create 3 senders: 1 invalid, 1 failed, 1 on cooldown
- [ ] Call `get_next_eligible_sender()`
- [ ] Verify error message lists all 3 senders
- [ ] Verify error message explains why each is ineligible

### 5. Create Multi-Sender Failover Test Suite
_Requirements: 3.4, 3.5_

Create test file `tests/test_multi_sender_failover.py` that verifies:

5.1 Valid sender selected when invalid exists
- [ ] Create 2 senders: one healthy, one `credentials_invalid`
- [ ] Call `get_next_eligible_sender()`
- [ ] Verify only healthy sender returned

5.2 After recovery, both senders eligible
- [ ] Update invalid sender password via endpoint
- [ ] Verify sender returns to `health_status = "healthy"`
- [ ] Call `get_next_eligible_sender()` twice
- [ ] Verify both senders selected (round-robin)

5.3 Campaign continues after sender recovery
- [ ] Create campaign with emails in queue
- [ ] Update sender from invalid to healthy
- [ ] Verify campaign can process queued emails
- [ ] Verify emails send successfully

5.4 Campaign data preserved through recovery
- [ ] Create campaign before credential issue
- [ ] Verify campaign record unchanged
- [ ] Update sender credentials
- [ ] Verify campaign record still exists
- [ ] Verify campaign fields (sent_count, failed_count, etc.) intact

### 6. Create Credential Diagnostic Script
_Requirements: 2.1, 2.2, 3.1, 3.2_

Create executable script `diagnostic_credentials.py` that:

6.1 Display encryption system status
- [ ] Check if encryption key is set
- [ ] Display key length and format
- [ ] Run roundtrip test
- [ ] Report pass/fail

6.2 List all SMTP senders and status
- [ ] Query all senders from database
- [ ] Display email, host, health_status
- [ ] For each sender, attempt decryption
- [ ] Report which senders can/cannot be decrypted

6.3 Provide remediation steps
- [ ] For each invalid sender, suggest `POST /api/email/senders/{id}/update-password`
- [ ] Include link to documentation
- [ ] Suggest contacting support if issue persists

### 7. Create Campaign Health Check Script
_Requirements: 2.3, 2.4, 3.4_

Create executable script `diagnostic_campaigns.py` that:

7.1 List all campaigns and status
- [ ] Display campaign name, status, sent/queued/failed counts
- [ ] Identify campaigns stuck in queue

7.2 Identify campaigns unable to send
- [ ] For stuck campaigns, check available senders
- [ ] List ineligible senders and reasons
- [ ] Identify if credential issue is blocking

7.3 Provide remediation guidance
- [ ] Suggest which sender needs password update
- [ ] Provide timeline for campaign resume
- [ ] Link to credential recovery documentation

### 8. Create User Documentation
_Requirements: 2.1, 2.6_

Create document `docs/CREDENTIAL_RECOVERY_GUIDE.md` that includes:

8.1 When credentials fail (what user sees)
- [ ] Explain "credentials_invalid" status
- [ ] Explain why credentials might fail
- [ ] Show error messages user will see

8.2 Step-by-step recovery process
- [ ] Navigate to SMTP Sender Settings
- [ ] Find sender with invalid status
- [ ] Click "Re-enter Password" or similar
- [ ] Provide new SMTP password
- [ ] System tests connection
- [ ] Password saved and verified

8.3 Troubleshooting section
- [ ] "Password update failed" - check SMTP credentials
- [ ] "Still can't send emails" - check if other senders available
- [ ] "How often do credentials fail?" - when and why

8.4 FAQ section
- [ ] Can I recover old credentials? No
- [ ] Will my campaigns be lost? No
- [ ] How long does recovery take? Instant

### 9. Create Developer Documentation
_Requirements: 2.5, 3.1, 3.6_

Create document `docs/SMTP_ENCRYPTION_INTERNALS.md` that includes:

9.1 Encryption system overview
- [ ] Fernet symmetric encryption
- [ ] Key from `LEADPILOT_ENCRYPTION_KEY` environment variable
- [ ] One-time encryption at credential creation
- [ ] Graceful decryption failure handling

9.2 Credential lifecycle
- [ ] User enters plaintext password
- [ ] `encrypt_key()` encrypts with current key
- [ ] Token stored in `encrypted_password` field
- [ ] On retrieve: `decrypt_key()` decrypts token
- [ ] Plaintext passed to SMTP connection

9.3 Failure handling strategy
- [ ] Permanent failures (decryption, auth) → no retry
- [ ] Temporary failures (network, rate limits) → exponential backoff
- [ ] Keyword detection to classify failures
- [ ] Clear error messages in logs

9.4 Key rotation considerations
- [ ] Never change key without re-encrypting all credentials
- [ ] If key changed: existing credentials become unrecoverable
- [ ] Recovery mechanism: `POST /api/email/senders/{id}/update-password`
- [ ] Example: environment with old key → restore credentials → change key

9.5 Adding new SMTP features safely
- [ ] Always use `encrypt_key()` for passwords
- [ ] Always use `decrypt_key()` for retrieval
- [ ] Never store plaintext passwords
- [ ] Test encryption roundtrip before deploy

### 10. Integration Verification
_Requirements: 2.1-2.6, 3.1-3.6_

Perform complete end-to-end workflow test manually:

10.1 Application startup with encryption validation
- [ ] Start app with valid encryption key
- [ ] Verify startup logs show "Encryption key validated"
- [ ] Verify no startup errors

10.2 Create new SMTP sender
- [ ] Create sender with valid credentials
- [ ] Send test email
- [ ] Verify success

10.3 Simulate encryption key mismatch
- [ ] Manually update sender.encrypted_password in database to invalid token
- [ ] Restart application
- [ ] Verify sender marked `credentials_invalid`
- [ ] Verify error message: "No healthy SMTP senders available"

10.4 User recovers credential via endpoint
- [ ] Get current SMTP password for sender
- [ ] Call `POST /api/email/senders/{id}/update-password` with password
- [ ] Verify 200 OK response
- [ ] Verify sender now has `health_status = "healthy"`

10.5 Campaign resumes successfully
- [ ] Create campaign with queued emails
- [ ] Send test email
- [ ] Verify emails sent successfully
- [ ] Verify campaign progresses

10.6 Data preservation verified
- [ ] Query campaign record
- [ ] Verify created_at, started_at unchanged
- [ ] Verify lead count unchanged
- [ ] Verify email logs intact

### 11. Final Validation
_Requirements: All_

Confirm all requirements met:

11.1 Verify requirement coverage
- [ ] 2.1 User can reconfigure password ← Covered by test 2
- [ ] 2.2 Credential validation succeeds ← Covered by test 2
- [ ] 2.3 Sender becomes eligible ← Covered by test 4, 5
- [ ] 2.4 Campaigns resume ← Covered by test 5, 10
- [ ] 2.5 Early validation prevents sends ← Covered by test 3, 10
- [ ] 2.6 Clear guidance on issues ← Covered by test 3, 8
- [ ] 3.1 Encryption key validation ← Covered by test 1, 6
- [ ] 3.2 Roundtrip encryption works ← Covered by test 1
- [ ] 3.3 New credentials work ← Covered by test 2, 10
- [ ] 3.4 Round-robin still works ← Covered by test 5
- [ ] 3.5 Campaign data preserved ← Covered by test 5, 10
- [ ] 3.6 Temp vs permanent distinction ← Covered by test 3

11.2 Regression testing
- [ ] Run existing test suites (test_email_service.py, etc.)
- [ ] Verify no breaking changes
- [ ] Verify backward compatibility

11.3 Documentation review
- [ ] User guide is clear and complete
- [ ] Developer guide is accurate
- [ ] Code comments up to date
- [ ] API documentation updated

11.4 Issue resolution confirmation
- [ ] Original error no longer occurs
- [ ] User can recover from credential failures
- [ ] Campaigns can resume after recovery
- [ ] No data loss

---

## Notes

**Implementation Status:**
- Core fixes already exist in codebase
- Tests validate the existing implementation
- Diagnostic tools help troubleshoot issues
- Documentation explains the system
- Final verification confirms end-to-end functionality

**Key Success Factors:**
1. All tests pass without modification to existing code
2. Diagnostic tools correctly identify credential issues
3. User can recover without technical intervention
4. No data is lost or corrupted during recovery
5. Clear error messages guide users to solution
