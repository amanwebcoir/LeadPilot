# LeadPilot Transformation Design

## 1. Existing Architecture (Inspected)
- `app.py` (1,844 lines): Monolithic FastAPI app with routes for Dashboard, Campaigns, Sources, Leads, Enrichment, Intelligence, Outreach, Settings, AI Provider APIs, and Email Queue APIs. Uses `@app.on_event("startup")` / `@app.on_event("shutdown")`.
- `backend/db.py`: SQLAlchemy 2.0 + SQLite (WAL mode) with additive versioned migrations (`leadpilot_schema_migrations` v1–v3). Core models: `AppUser`, `Campaign`, `Lead`, `ScrapeJob`, `PipelineJob`, `IntelligenceReport`.
- `backend/ai_models.py` & `backend/ai_provider.py`: Multi-key + multi-model AI provider manager with encrypted keys and request logs.
- `backend/email_models.py`, `backend/email_queue.py`, `backend/email_runner.py`, `backend/email_sender.py`, `backend/email_service.py`, `backend/email_campaign.py`, `backend/email_outreach.py`: Full SMTP queue with `SMTPQuotaPause`, claim tokens, `outcome_unknown` recovery, and `EmailSuppression`.
- `backend/services.py`: SSRF-safe HTTP fetching (`_safe_get`), Serper Maps scraping (`scrape_google_maps`), enrichment (`enrich_site`), WO Intelligence audit (`audit_site`), Groq chat (`ai`), and outreach generation (`generate_outreach_email`).
- `backend/runner.py`: Background `ThreadPoolExecutor` for scrape jobs and AI pipeline jobs with pause/resume/stop.
- `templates/`: Jinja2 templates (`base.html`, `dashboard.html`, `campaigns.html`, `sources.html`, `leads.html`, `enrichment.html`, `intelligence.html`, `outreach.html`, `settings.html`, `_pipeline_bar.html`).
- `tests/`: 155 passing pytest tests.

## 2. Identified Issues
1. **Oversized `app.py`** (1,844 lines) mixing UI routes, API endpoints, and business logic.
2. **Missing LangChain & LangGraph** orchestration layer.
3. **Fragmented Navigation**: 8 sidebar items including separate Enrichment and Intelligence pages.
4. **Missing Reply Tracking & Follow-up Automation**: No models/services for incoming replies, sync checkpoints, or follow-up scheduling.
5. **Missing Email Approval Workflow**: No approval state separating generated drafts from sendable emails.
6. **Audit Report UI**: Displays `<pre>` raw text blocks instead of readable cards, completeness indicators, and visual scores.

## 3. Proposed Architecture (Incremental, Non-Breaking)
- Keep all existing modules and imports intact so the 155 baseline tests stay green.
- Add new cohesive packages:
  - `backend/ai/`:
    - `output_schemas.py` — Pydantic schemas for Intelligence, Qualification, EmailDraft, ReplyClassification, FollowUpRecommendation.
    - `prompts.py` — LangChain-compatible prompt templates (works with `langchain-core` if installed, or clean fallback).
    - `groq_client.py` — Groq-primary LLM wrapper using `langchain_groq` / `groq` with rate-limit, timeout, and structured-output validation.
  - `backend/workflows/`:
    - `state.py` — `LeadWorkflowState` TypedDict/dataclass (no secrets stored).
    - `routing.py` — Conditional edge functions (invalid, duplicate, incomplete, qualified, not_approved, quota_paused, replied, unsubscribed, hard_bounce).
    - `checkpoints.py` — Persistent SQLite checkpoint store backed by `workflow_checkpoints` table.
    - `graph.py` — Resumable lead-processing workflow orchestrator using LangGraph (`langgraph.graph.StateGraph`) when installed, with identical deterministic state-machine execution.
  - `backend/services/tracking/`:
    - `reply_tracker.py` — Modular IMAP reply reader, lead/thread matcher, duplicate preventer, and sync checkpoint manager.
    - `followup_service.py` — Configurable follow-up scheduler with conservative defaults and automatic cancellation on reply/unsubscribe/bounce/pause.
  - Additive Migration v4 in `backend/db.py`:
    - `workflow_checkpoints` table
    - `email_replies` table
    - `inbox_sync_state` table
    - `follow_up_schedules` table
    - `email_queue.approval_status` column (default `'approved'` for backward compatibility with existing queued items, `'pending_approval'` for newly generated drafts requiring review)
- `templates/base.html`: Simplify main navigation to 5 non-technical items (`Dashboard`, `Find Leads`, `Lead Intelligence`, `Outreach Studio`, `Settings`).
- `templates/intelligence.html`: Unified Lead Intelligence view combining Enrichment + Intelligence + modern Audit Report UI.
- `templates/outreach.html`: Enhanced Outreach Studio with reply/follow-up/approval metrics, search, and filters.

## 4. Security & Failure Recovery
- No authentication added.
- Bound to `127.0.0.1` by default.
- Existing SSRF protection in `backend/services.py` preserved.
- Existing encryption key & `.env` untouched.
- All workflow checkpoints exclude API keys and SMTP passwords.
- All new tests use temporary SQLite DBs and mocked HTTP/SMTP/AI calls.
