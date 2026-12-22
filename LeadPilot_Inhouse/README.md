# LeadPilot In-house SaaS

A modular, single-company LeadPilot workspace focused on concurrent Google Maps lead scraping, enrichment, website audits, and personalized outreach drafts.

## Features
- Dashboard and campaign management
- **Google Maps-only lead scraping** (via Serper Maps API with pagination, ratings, reviews, phone, address, website, and automatic deduplication)
- **Concurrent multi-campaign runner** (run up to 4 Google Maps campaigns simultaneously with live progress polling)
- Lead database with search, rating display, status updates, campaign filters, and CSV export
- Lead enrichment (website email & phone extraction)
- Lead intelligence: website audit (SEO/CTA/viewport/HTTPS/alt checks) and Groq AI summary
- AI-personalized outreach drafts, campaign-wise CSV export, and SMTP email sending with delivery logs
- Settings and live connection status

## Run on Windows PowerShell
```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
# Create .env locally and set the API keys, existing persistent encryption key,
# and LEADPILOT_SESSION_SECRET described below.
python -m backend.auth_cli create-user
uvicorn app:app --reload
```
Open http://127.0.0.1:8000

> Note: After editing `.env`, restart the `uvicorn` process so the new values take effect.
> Set `LEADPILOT_ENCRYPTION_KEY` before adding SMTP accounts; it protects stored SMTP passwords and must remain stable across restarts.

## Environment
The supported LLM providers can be configured from `.env` instead of the Settings manager: `GROQ_API_KEY` / `GROQ_MODEL`, `OPENROUTER_API_KEY` / `OPENROUTER_MODEL`, `GEMINI_API_KEY` / `GEMINI_MODEL`, and `HUGGINGFACE_API_KEY` / `HUGGINGFACE_MODEL`. Use `*_API_KEYS` and `*_MODELS` for comma-separated multiple keys or models. When at least one complete environment provider/model pair is configured, environment configuration is authoritative and Settings/database AI keys and models are not used. If no complete environment pair is present, the existing Settings/database provider manager remains active. Requests are recorded in the recent AI request log and usage summary without storing API key values or prompts. Restart LeadPilot after changing `.env`.

Other environment settings include `SERPER_API_KEY`, `LEADPILOT_ENCRYPTION_KEY`, `LEADPILOT_SESSION_SECRET`, `LEADPILOT_SESSION_COOKIE_SECURE`, `LEADPILOT_TESTING_AUTH_BYPASS`, `DATABASE_URL`, and `COMPANY_NAME`.

Example (replace placeholders locally; never commit the real keys):

```dotenv
GROQ_API_KEY=your-groq-key
GROQ_MODELS=model-id-one,model-id-two
OPENROUTER_API_KEY=your-openrouter-key
OPENROUTER_MODELS=provider/model-one,provider/model-two
GEMINI_API_KEY=your-gemini-key
GEMINI_MODEL=your-gemini-model-id
HUGGINGFACE_API_KEY=your-huggingface-token
HUGGINGFACE_MODELS=organization/model-one,organization/model-two
```

Hugging Face also accepts `HF_TOKEN` as an alias for `HUGGINGFACE_API_KEY`.

Authentication requires a private `LEADPILOT_SESSION_SECRET` (at least 32 characters). Generate and save it locally:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Keep `LEADPILOT_SESSION_COOKIE_SECURE=true` (the default) for HTTPS. For loopback-only HTTP development, set it to `false`; never use that setting on a network-facing deployment. Create the first login account interactively with `python -m backend.auth_cli create-user`. If hidden terminal input is unavailable, use `python -m backend.auth_cli create-user --generate`; it creates a unique username and strong password and displays that password once. No default account or password is created.

All pages and APIs require login except `/login` and static assets. Browser mutations require a CSRF token. For isolated local testing only, set the bypass in PowerShell before starting LeadPilot:

```powershell
$env:LEADPILOT_TESTING_AUTH_BYPASS = "true"
python -m uvicorn app:app --reload
```

The bypass applies only to direct loopback connections without proxy-forwarding headers; other requests still require authentication and CSRF. If no session secret is configured, this mode uses a random per-process secret. Do not enable this on a shared or production deployment. Set the value to `"false"` or remove it from the process environment to restore normal authentication. If you have existing SMTP passwords or AI keys stored in the database, keep the current `LEADPILOT_ENCRYPTION_KEY` unchanged.

For an optional local SMTP fallback, add the following to `.env` and set `SMTP_ENV_ENABLED=true` only when you want to use it:

```dotenv
SMTP_ENV_ENABLED=false
SMTP_ENV_HOST=smtp.gmail.com
SMTP_ENV_PORT=587
SMTP_ENV_ENCRYPTION_TYPE=starttls
SMTP_ENV_USERNAME=your-address@gmail.com
SMTP_ENV_PASSWORD=your-provider-app-password
SMTP_ENV_SENDER_EMAIL=your-address@gmail.com
SMTP_ENV_SENDER_NAME=LeadPilot Local Test
```

Restart LeadPilot after changing `.env`. The environment sender is used only when no healthy database sender is eligible; database sender records and their round-robin are unchanged. Its SMTP connection is tested before it is treated as healthy. The environment password is not written to the database, and this option does not enqueue a test email. The existing background worker can process already-pending messages, so ensure only intended recipients are queued while the fallback is enabled. Keep `.env` private and do not change `LEADPILOT_ENCRYPTION_KEY`.

## Send email
1. Sign in, then configure your SMTP credentials in **Settings**.
2. In **Settings**, add an SMTP account and use **Activate** after its connection test succeeds.
3. Ensure campaign leads have email addresses and website intelligence.
4. In **Outreach Studio**, choose a campaign, select **Generate All Emails**, then **Send All**.
5. Check the delivery logs in Outreach Studio for sent or failed messages.

SMTP accounts are inactive until explicitly activated. Use an app password where your mail provider requires one. This is an in-house, single-tenant application; send only to appropriate recipients and follow your provider's sending policies.

Email queue items are atomically claimed by a worker; abandoned processing claims become eligible for recovery after 15 minutes. SMTP cannot guarantee exactly-once delivery if the provider accepts a message but the connection fails before LeadPilot receives confirmation. In that ambiguous case, retry/recovery may cause a duplicate, so review delivery logs and reconcile with the SMTP provider.

Interrupted Google Maps scrapes preserve already saved leads and page progress, deduplicate results on replay, and resume queued work at application startup. Interrupted AI pipeline jobs retain completed-lead checkpoints and remain paused until an operator resumes them.

Outreach statistics distinguish the number of queue records actually created from skipped leads and source leads without email addresses.
