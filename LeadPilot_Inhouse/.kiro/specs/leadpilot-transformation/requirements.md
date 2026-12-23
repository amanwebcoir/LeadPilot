# LeadPilot Transformation Requirements

## 1. Purpose
Transform the existing `LeadPilot_Inhouse` application into a clean, modular, intelligent, and automated Lead Generation and Email Outreach platform **in place**, preserving the existing SQLite database, `.env`, encryption key, and passing test baseline (155 passed).

## 2. Core Functional Requirements

### FR-1: Clean Architecture & Maintainability
- Keep `app.py` concise and focused on FastAPI initialization, routing composition, and lifecycle.
- Organize new capabilities cleanly under `backend/ai/`, `backend/workflows/`, `backend/services/`, and additive `backend/db.py` / `backend/models` modules without breaking existing imports.
- Avoid circular imports, duplicate business logic, and unnecessary wrappers.
- Use type hints, Pydantic schemas, clear naming, and concise docstrings.

### FR-2: LangChain & Groq Integration
- Groq must remain the primary AI provider (never replaced with OpenAI/Gemini).
- Provide LangChain-based Groq client/factory, prompt templates, and Pydantic-validated structured outputs for:
  - Lead analysis & business intelligence
  - Lead qualification
  - Personalized email generation
  - Reply classification
  - Follow-up recommendations
- Gracefully handle invalid AI outputs, rate limits (429), timeouts, and context-length errors without crashing or fabricating data.
- Never store API keys or SMTP passwords inside workflow state.

### FR-3: LangGraph Persistent, Resumable Workflow
- Implement a persistent, resumable lead-processing graph:
  `Lead Discovery → Lead Extraction → Lead Cleaning → Deduplication → Enrichment → Intelligence Audit → Lead Qualification → Email Generation → Approval → Email Sending → Reply Tracking → Response Classification → Follow-up Scheduling`
- Conditional routing:
  - Invalid lead → skip email generation
  - Duplicate → skip insertion
  - Incomplete enrichment → preserve incomplete status
  - Qualified → generate email
  - Not approved → wait for approval
  - SMTP quota exceeded → pause sender
  - Reply detected → cancel follow-up
  - Unsubscribe → suppress future outreach
  - Hard bounce → suppress further attempts
- Orchestrate existing services rather than replacing them.
- Persist checkpoints in SQLite.

### FR-4: Scraping Without Arbitrary Application Caps
- Ensure no arbitrary hardcoded caps (100, 500, 1000) block pagination.
- Support complete pagination, incremental DB persistence, internal batch processing, duplicate prevention, accurate extraction statistics, and pause/resume.
- Never bypass external API quotas, rate limits, or provider terms. Never fabricate data.

### FR-5: Unified Lead Intelligence Page
- Merge Enrichment and Intelligence into a single **Lead Intelligence** experience (`/intelligence`, with `/enrichment` redirecting or remaining accessible).
- Automatically clean, deduplicate, enrich, verify contact info, run AI intelligence analysis, calculate lead quality/confidence, qualify leads, and generate personalized emails.
- Distinguish verified, inferred, and unavailable information.
- Allow failed records to be retried without reprocessing successful records.

### FR-6: Modern Audit Report UI
- Redesign the WO Intelligence audit report for non-technical users.
- Include score cards, status indicators, expandable sections, simple visual bars/charts, lead overview, company info, business & contact intelligence, data completeness, AI audit scores, and recommended actions.
- Hide raw JSON, technical logs, and internal IDs from ordinary users.

### FR-7: Automated Email Generation & Approval
- Generate personalized emails automatically after enrichment and intelligence using Groq + LangChain.
- Support preview, edit, regenerate, approve individually, approve selected, and approve campaign.
- Never send generated emails without required campaign approval when approval is enabled.

### FR-8: Outreach Studio Enhancements
- Preserve and enhance Outreach Studio with real database records: campaigns, total leads, qualified, generated, approved, sent, failed, pending, replies, positive/negative replies, scheduled follow-ups, unsubscribes.
- Lead table with search, filters, sorting, and pagination.
- Preserve historical sent emails; never overwrite previous email records.

### FR-9: Automatic Reply Tracking
- Modular inbox integration supporting IMAP (and Gmail API hook/config) with clear disconnected status when unconfigured.
- Match incoming replies to leads and threads, prevent duplicates, maintain sync checkpoints.
- Classify replies via LangChain + Groq: `Interested`, `Not Interested`, `Positive`, `Negative`, `Meeting Requested`, `Out of Office`, `Unclear`.
- Never fabricate replies.

### FR-10: Automatic Follow-up System
- Configurable delay, max follow-up count (conservative default), templates, scheduling, history, retry handling.
- Automatic cancellation on reply, unsubscribe, hard bounce, campaign pause, or SMTP quota pause.
- Display scheduled follow-ups and reasons in Outreach Studio.

### FR-11: SMTP Reliability
- Preserve existing `SMTPQuotaPause` (`550 5.4.5 Daily user sending limit exceeded`), manual resume, ambiguous send (`outcome_unknown`) handling, retry preservation, and duplicate prevention.

### FR-12: Simple Non-Technical Navigation
- Main navigation limited to 5 items:
  1. Dashboard (`/`)
  2. Find Leads (`/sources`)
  3. Lead Intelligence (`/intelligence`)
  4. Outreach Studio (`/outreach`)
  5. Settings (`/settings`)
- Keep secondary routes (`/campaigns`, `/leads`, `/enrichment`) working for backwards compatibility.

### FR-13: Database Safety & Security
- Preserve existing SQLite DB; use additive migrations only (version 4+).
- Preserve `.env` and `LEADPILOT_ENCRYPTION_KEY`.
- No authentication/login system added.
- Bind to `127.0.0.1` by default, maintain SSRF protection, sanitize outputs, never leak secrets in logs/frontend.

### FR-14: Testing
- Preserve all 155 existing tests.
- Add unit, integration, and workflow tests using mocks and temporary databases (never real emails or paid AI calls).
