# Sending Email from LeadPilot

## 1. Configure the application

Create a private `.env` file and configure the Serper and AI provider keys needed to collect and analyze leads. For a new installation only, generate a persistent `LEADPILOT_ENCRYPTION_KEY` before adding SMTP accounts:

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Put the generated value in `.env` only for a new installation and keep it unchanged. It encrypts saved SMTP passwords. If an encryption key is already configured, do not regenerate or replace it. Restart the application after changing `.env`.

LeadPilot does not require login. Keep the local development server bound to `127.0.0.1`; do not expose it to a shared network.

The AI provider manager also reads Groq, OpenRouter, Gemini, and Hugging Face API keys/models from `.env`. Use `<PROVIDER>_API_KEY` and `<PROVIDER>_MODEL`, or comma-separated `<PROVIDER>_API_KEYS` and `<PROVIDER>_MODELS` for multiple credentials/models. If at least one complete environment provider/model pair is configured, these values are authoritative and database-configured AI keys/models are not used. Requests appear in **Settings → Recent AI requests** and the usage summary without storing key values or prompts. Restart LeadPilot after editing `.env`. The settings page shows configured provider names and model IDs, but never the API keys.

## 2. Add and activate an SMTP account

1. Open **Settings** in LeadPilot.
2. Choose **Add SMTP Account** and enter the SMTP host, port, encryption mode, username, password/app password, and sender address.
3. Select **Test & Add Account**. LeadPilot checks the SMTP connection before saving it.
4. Select **Activate** for the new account. New accounts are inactive until explicitly activated.

## Optional environment SMTP fallback for local testing

Add these settings to `.env` (do not change `LEADPILOT_ENCRYPTION_KEY`):

```dotenv
SMTP_ENV_ENABLED=true
SMTP_ENV_HOST=smtp.gmail.com
SMTP_ENV_PORT=587
SMTP_ENV_ENCRYPTION_TYPE=starttls
SMTP_ENV_USERNAME=your-address@gmail.com
SMTP_ENV_PASSWORD=your-provider-app-password
SMTP_ENV_SENDER_EMAIL=your-address@gmail.com
SMTP_ENV_SENDER_NAME=LeadPilot Local Test
```

Restart the LeadPilot process after editing `.env`. Set `SMTP_ENV_ENABLED=false` to turn this sender off. It is an in-memory fallback used only when there is no healthy, active database sender; it does not create or overwrite database accounts or join database round-robin. Its SMTP connection/login is checked before it is marked healthy. It does not enqueue a test email, but the existing background worker can process already-pending messages, so ensure only intended recipients are queued while the fallback is enabled. Keep `.env` private.

If any sender returns Gmail's `550 5.4.5` daily sending-limit error, LeadPilot records a persistent global SMTP pause. Automatic delivery and sender fallback stop; the queue is not repeatedly retried against the exhausted quota. After Gmail's quota reset, open **Settings → Provider quota pauses** and manually select **Resume after quota reset**. All quota-deferred queue items return to their prior pending/retry state.

## 3. Generate and send campaign emails

1. Make sure the campaign has leads with email addresses. Run enrichment if contact details are missing.
2. Run the website intelligence/audit step; personalized email generation requires intelligence for each lead.
3. Open **Outreach Studio**, choose the campaign, and select **Generate All Emails**.
4. Review the ready-to-send count, then select **Send All** and confirm.
5. Review the delivery logs and campaign counts for sent or failed messages.

The sender selector observes each database account's configured hourly and daily limits and considers all eligible accounts in round-robin order. If no email is sent, check that an SMTP account is active and healthy, that its credentials still work, and that eligible leads have both an email address and intelligence data. Send All handles up to 20 items per request and reports remaining work.

Messages whose SMTP connection fails after sending begins are marked `outcome_unknown`; they are not retried automatically. Check delivery records before choosing either **Mark sent** or **Retry (duplicate risk)** in Outreach Studio. SMTP acceptance does not guarantee inbox delivery or exactly-once delivery.

Use provider-approved SMTP credentials (often an app password), respect provider sending limits, and contact only appropriate recipients.
