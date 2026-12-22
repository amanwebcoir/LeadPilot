# SMTP Credential Decryption Failure – Bugfix Specification

## Introduction

**Feature:** SMTP Sender Management with Encrypted Credentials

**Scope:** LeadPilot email infrastructure allows users to configure multiple SMTP accounts. All passwords are encrypted using Fernet symmetric encryption with a persistent key from `LEADPILOT_ENCRYPTION_KEY` environment variable.

**Issue:** When senders are created, their passwords are encrypted and stored in the database. Under certain conditions (encryption key mismatch, key rotation without credential re-encryption), stored passwords cannot be decrypted on retrieval. This prevents users from sending emails and leaves senders marked as `credentials_invalid` with no path to recovery.

**Current Log Output:**
```
No eligible senders: No healthy SMTP senders available:
- amanwebcoir@gmail.com: Invalid credentials (password decryption failed)
```

---

## Bug Analysis

### Current Behavior (Defect)

#### 1.1 Encryption Key Mismatch During Retrieval
**WHEN** a sender's encrypted password in the database was encrypted with Encryption Key A, but the application attempts to decrypt it using Encryption Key B (current key in .env)  
**THEN** the decryption fails with `InvalidToken` error, the sender health_status is set to `credentials_invalid`, and the sender is excluded from round-robin selection indefinitely.

#### 1.2 No User Recovery Path for Invalid Credentials
**WHEN** a sender has `health_status = "credentials_invalid"`  
**THEN** the application displays an error message but provides no mechanism for the user to re-enter the password and recover the sender.

#### 1.3 Campaigns Cannot Send Due to Credential Failure
**WHEN** all configured SMTP senders have `health_status = "credentials_invalid"`  
**THEN** the email queue cannot select any eligible sender, campaigns remain queued indefinitely, and no emails are sent.

#### 1.4 Credential Validation Happens Too Late
**WHEN** the email sender is selected for send but credentials fail to decrypt during send attempt  
**THEN** the email is marked as permanently failed, the sender is marked as `credentials_invalid`, and retry logic does not distinguish permanent (credential) failures from temporary (network) failures.

---

### Expected Behavior (Correct)

#### 2.1 User Can Reconfigure SMTP Password When Invalid
**WHEN** a user visits the sender settings and sees a sender marked with `credentials_invalid` status  
**THEN** the user can click "Re-enter Password", provide the correct SMTP password, the application tests the connection with the new password, encrypts it with the current key, and stores it in the database.

#### 2.2 Credential Validation Succeeds After Reconfiguration
**WHEN** a user successfully re-enters and updates the SMTP password via the credential update endpoint  
**THEN** the new password is encrypted with the current `LEADPILOT_ENCRYPTION_KEY`, stored in the database, decrypted successfully on next access, and the sender health_status is reset to `healthy`.

#### 2.3 Sender Becomes Eligible Again After Credential Recovery
**WHEN** a sender's credentials are successfully reconfigured and health_status returns to `healthy`  
**THEN** the sender is included in the round-robin selection process for future email sends.

#### 2.4 Campaigns Resume Sending After Sender Recovery
**WHEN** at least one sender with `health_status = "healthy"` is available  
**THEN** the email queue successfully selects a sender, emails are sent, and campaigns progress normally.

#### 2.5 Early Credential Validation Prevents Send Attempts with Bad Credentials
**WHEN** an email is about to be sent via a sender  
**THEN** the application validates that the sender's encrypted password can be decrypted before attempting SMTP connection. If decryption fails, the email is marked as permanently failed and the sender is marked `credentials_invalid` without retry scheduling.

#### 2.6 Clear Guidance on Credential Issues
**WHEN** an email fails due to credential decryption failure  
**THEN** the error message indicates that the SMTP password needs to be reconfigured, and the user is directed to the sender settings to update the password.

---

### Unchanged Behavior (Regression Prevention)

#### 3.1 Encryption Key Validation on Startup
**WHEN** the application starts  
**THEN** the `LEADPILOT_ENCRYPTION_KEY` is validated to be present, properly formatted (44-char base64), and functional (encrypt/decrypt roundtrip test passes).

#### 3.2 Roundtrip Encryption Works
**WHEN** a password is encrypted with `encrypt_key()` and immediately decrypted with `decrypt_key()`  
**THEN** the plaintext is recovered correctly.

#### 3.3 New Credentials Work After Creation
**WHEN** a new SMTP sender is created with a password  
**THEN** the password is encrypted with the current encryption key, stored in the database, and can be decrypted on next access.

#### 3.4 Multi-Account SMTP Round-Robin Still Works
**WHEN** multiple SMTP senders with `health_status = "healthy"` are configured  
**THEN** the round-robin selector rotates through them in priority order, respecting hourly and daily rate limits.

#### 3.5 Campaign Data Preservation
**WHEN** a sender credential is reconfigured  
**THEN** all campaign records, email logs, delivery history, and lead data remain unchanged.

#### 3.6 Temporary vs Permanent Failure Distinction
**WHEN** an email fails to send  
**THEN** the application distinguishes between:
- **Permanent failures** (credential decryption issues, authentication failures) → no retry, mark sender `credentials_invalid`
- **Temporary failures** (network timeouts, rate limits, SMTP server errors) → retry with exponential backoff

---

## Summary of Deliverables

The fix must:

1. ✅ Provide a secure credential update endpoint that re-encrypts passwords with the current key
2. ✅ Test SMTP connection before persisting new credentials
3. ✅ Validate credentials early (before SMTP attempt) to catch decryption failures
4. ✅ Distinguish permanent (credential) failures from temporary (network) failures in retry logic
5. ✅ Preserve all campaign data, leads, and email history
6. ✅ Provide clear error messages guiding users to reconfigure credentials
7. ✅ Allow senders to recover from `credentials_invalid` status
8. ✅ Include diagnostic tests for encryption roundtrip and credential recovery
9. ✅ Maintain backward compatibility with existing SMTP multi-account setup
10. ✅ Never delete credentials, reset the database, or generate a new encryption key automatically
