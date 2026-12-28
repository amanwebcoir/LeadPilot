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
# Create .env locally and set the API keys and existing persistent encryption key.
uvicorn app:app --reload --host 127.0.0.1
```
Open http://127.0.0.1:8000. LeadPilot is unauthenticated; keep Uvicorn bound to loopback for local-only use.

> Note: After editing `.env`, restart the `uvicorn` process so the new values take effect.
> Set `LEADPILOT_ENCRYPTION_KEY` before adding SMTP accounts; it protects stored SMTP passwords and must remain stable across restarts.

## Environment
LeadPilot supports two LLM providers: Groq (cloud) and Ollama. Configure `GROQ_API_KEY` and optionally `GROQ_MODEL`; Ollama uses `OLLAMA_BASE_URL` (default `http://localhost:11434/v1`) and `OLLAMA_MODEL` (default `gemma4:e4b`). `OLLAMA_API_KEY` is optional for a protected or remote Ollama endpoint. `*_API_KEYS` and `*_MODELS` accept comma-separated values. Groq is tried first and Ollama is used as fallback. Settings/database configurations for other providers are ignored. Requests are recorded in the recent AI request log and usage summary without storing API key values or prompts. Restart LeadPilot after changing `.env`.

Other environment settings include `SERPER_API_KEY`, `LEADPILOT_ENCRYPTION_KEY`, `DATABASE_URL`, and `COMPANY_NAME`.

Worker pools are bounded and configurable with `LEADPILOT_SCRAPE_WORKERS` (default 4, maximum 32), `LEADPILOT_PIPELINE_WORKERS` (default 2, maximum 16), and `LEADPILOT_AI_WORKERS` (default 2, maximum 20). Tune these against provider quotas and database capacity; the synthetic benchmark does not establish an end-to-end production capacity.

Example (replace placeholders locally; never commit the real keys):

```dotenv
GROQ_API_KEY=your-groq-key
GROQ_MODEL=openai/gpt-oss-20b
OLLAMA_BASE_URL=http://localhost:11434/v1
OLLAMA_MODEL=gemma4:e4b
OLLAMA_API_KEY=your-ollama-key-if-required
```

There is no login or password protection. Run locally on `127.0.0.1` and do not expose this development application to a network. Keep the existing `LEADPILOT_ENCRYPTION_KEY` unchanged if SMTP passwords or AI keys are already stored in the database.

## Database backup and recovery

For SQLite, `POST /admin/backups` creates an online, integrity-checked snapshot under `data/backups/`; `GET /admin/backups` lists recent snapshots and `GET /admin/backups/verify?name=<filename>` verifies one. These administrative routes accept loopback requests by default. Set `LEADPILOT_ADMIN_ALLOWLIST` to comma-separated trusted IP addresses or CIDRs when office-network access is needed. Backup files are ignored by Git and should also be copied to protected off-host storage.

For PostgreSQL, the application reports backup as unsupported and recommends a deployment-managed `pg_dump`. Run it from a secured host using the deployment's secret manager, verify the dump with `pg_restore --list`, and store it off-host. Do not put credentials in shell history or command arguments.

Restore procedure: stop the application, preserve the current database file, verify the selected SQLite snapshot, and restore it to a new filename with `restore_sqlite_backup_to_new_file` from `backend.backup`. Review that file, then perform any operational cutover manually while the application is stopped. LeadPilot never overwrites or restores into the active database automatically. For PostgreSQL, use the deployment's documented restore process into a separate database and validate it before cutover.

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

Restart LeadPilot after changing `.env`. The environment sender is used only when no healthy database sender is eligible; database sender records and their round-robin are unchanged. Its SMTP connection is tested before it is treated as healthy. The environment password is not written to the database, and this option does not enqueue a test email. The existing background worker can process already-pending messages, so ensure only intended recipients are queued while the fallback is enabled. A provider quota response pauses all SMTP delivery (including fallback) until manually resumed in Settings after the provider's reset. Keep `.env` private and do not change `LEADPILOT_ENCRYPTION_KEY`.

## Send email
1. Open **Settings** and configure your SMTP credentials.
2. In **Settings**, add an SMTP account and use **Activate** after its connection test succeeds.
3. Ensure campaign leads have email addresses and website intelligence.
4. In **Outreach Studio**, choose a campaign, select **Generate All Emails**, then **Send All**.
5. Check the delivery logs in Outreach Studio for sent or failed messages.

SMTP accounts are inactive until explicitly activated. Use an app password where your mail provider requires one. This is an in-house, single-tenant application; send only to appropriate recipients and follow your provider's sending policies.

Email queue items are atomically claimed by a worker and campaign status is checked before work starts. A worker crash after SMTP sending begins marks the item `outcome_unknown` rather than resending automatically. Check the recipient and provider records before resolving it; explicitly authorizing a retry can cause duplicate delivery. SMTP acceptance does not prove inbox delivery, and SMTP cannot guarantee exactly-once delivery after an ambiguous network failure.

Gmail's `550 5.4.5` daily quota response creates a persistent global SMTP pause. No alternate sender is automatically selected to bypass provider limits. After the provider's quota window has reset, open **Settings → Provider quota pauses** and select **Resume after quota reset**. This returns quota-deferred messages to their prior pending/retry state.

The Send All action processes at most 20 queue items per request and reports any remaining work. Repeat it to continue. Scrape target inputs have no application hard cap; actual results still depend on Google Maps/Serper availability and provider restrictions.

Interrupted Google Maps scrapes preserve already saved leads and page progress, deduplicate results on replay, and resume queued work at application startup. Interrupted AI pipeline jobs retain completed-lead checkpoints and remain paused until an operator resumes them.

Outreach statistics distinguish the number of queue records actually created from skipped leads and source leads without email addresses.
