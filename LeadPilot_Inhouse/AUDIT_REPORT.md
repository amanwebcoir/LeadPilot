# LeadPilot Codebase Audit Report

**Date**: 2024
**Purpose**: Assess current AI integrations and prepare for Hybrid Zero-Cost Multi-Provider Architecture implementation.

---

## 1. Project Overview

**Technology Stack**:
- Backend: FastAPI, SQLAlchemy (ORM), SQLite
- Frontend: Jinja2 templates with custom HTML/CSS
- AI: Groq (single provider currently), via OpenAI-compatible client
- Testing: pytest with mocks
- Deployment: Python 3.15+, uvicorn

**Entry Point**: `app.py` (Main FastAPI application)
**Database**: `backend/db.py` (SQLAlchemy models + engine)

---

## 2. Current AI Integration

### 2.1 Existing AI Provider Manager

**Files**:
- `backend/ai_provider.py` - Multi-key/multi-model manager (already sophisticated)
- `backend/ai_models.py` - SQLAlchemy models for provider/key/model management
- `backend/security.py` - API key encryption/decryption

**Current Capabilities**:
- Fallback chain: provider → key → model priority-ordered
- Per-key and per-model cooldowns (in-memory + DB)
- Error classification: rate_limit, auth_error, model_not_found, bad_request, server_error, timeout, connection_error, empty_response
- Task-based capability filtering (json_output, chat)
- Thread-safe operations with short-lived DB sessions
- Backward-compatible `ai_with_fallback()` wrapper
- Request logging to `AIRequestLog` table (audit trail, no PII)

**Provider Support**:
- Groq (via OpenAI-compatible endpoint)
- OpenRouter (via OpenAI-compatible endpoint)
- Google Gemini (via OpenAI-compatible endpoint)
- Hugging Face (via OpenAI-compatible endpoint)
- Extensible to other OpenAI-compatible providers

**Current Configuration** (from `.env`):
```
GROQ_API_KEY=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
GROQ_MODEL=openai/gpt-oss-120b
```

---

## 3. Current Database Schema

### 3.1 Existing Tables (Core LeadPilot)

**`campaigns`** - Lead generation campaigns
- id, name, category, location, created_at

**`leads`** - Individual prospects
- id, campaign_id, business_name, category, email, phone, website, address
- rating (float), reviews (int), place_id, source
- status (NEW|ANALYZED|QUALIFIED|CONTACTED|WON|LOST)
- score (int), pain_points (text), recommendations (text)
- subject (text), email_body (text)

**`scrape_jobs`** - Google Maps scraping jobs
- id, campaign_id, query, target_count, status (queued|running|completed|failed)
- found_count, saved_count, skipped_count
- error (text), progress_json
- claimed_at, claim_token (task claiming mechanism)
- created_at, started_at, finished_at

**`pipeline_jobs`** - AI enrichment/audit/outreach pipeline jobs
- id, campaign_id, mode (enrich|intelligence|outreach|full)
- status (queued|running|paused|stopped|completed|failed)
- total_count, done_count, success_count, failed_count
- current_lead (string), lead_ids_json, completed_ids_json
- error (text), claimed_at, claim_token
- created_at, started_at, finished_at

**`intelligence_reports`** - Detailed lead intelligence
- id, lead_id (unique FK), score, checks_json
- pain_points, insights, recommendations, outreach_suggestions, raw_report
- model_used (string), created_at, updated_at

**`app_users`** - Local authentication (currently disabled per requirements)
- id, username (unique), password_hash, is_active, created_at

### 3.2 AI-Related Tables (Already Present)

**`ai_providers`** - AI service definitions
- id, provider_name (unique), display_name, base_url
- enabled, priority, created_at, updated_at

**`ai_provider_keys`** - Encrypted API keys per provider
- id, provider_id (FK), friendly_name, encrypted_api_key
- enabled, priority, health_status, cooldown_until
- last_success_at, last_failure_at, last_error_category

**`ai_models`** - Model strings per provider
- id, provider_id (FK), model_id, display_name
- enabled, priority, capabilities (JSON), max_tokens
- health_status, cooldown_until, last_success_at, last_failure_at, last_error_category
- Constraint: unique(provider_id, model_id)

**`ai_request_logs`** - Audit trail (append-only)
- id, provider_name, provider_key_id, model_id, task_type
- success (bool), attempts, fallback_used, execution_time_ms
- error_category, created_at
- Index: created_at

### 3.3 Email-Related Tables (Not AI but Important)

**`email_campaigns`** - Email campaign definitions
- id, name, subject_template, body_template, etc.
- status, created_at, updated_at

**`email_queue`** - Email queue with status tracking
- id, email_campaign_id, to_email, subject, body
- status (pending|claimed|sent|failed), claimed_at, claim_token
- send_started_at, attempt_count, error_message
- last_attempt_at, next_retry_at

---

## 4. Current Workflows & AI Usage

### 4.1 Main AI Tasks

**Task: `website_audit`** (via `audit_site()` in services.py)
- Input: website URL, business name, category
- Output: score, pain_points, recommendations, insights
- Current Implementation: Direct Groq call → processes HTML structure
- Database: Stored in `IntelligenceReport` and backfilled to `Lead.pain_points`

**Task: `lead_enrichment`** (via `enrich_site()` in services.py)
- Input: website URL, business name
- Output: extracted email, phone
- Current Implementation: Web scraping + simple regex patterns (NOT AI-driven)
- Database: Stored directly in `Lead` table

**Task: `outreach_email`** (via `generate_outreach_email()` in services.py)
- Input: business_name, category, website, pain_points, recommendations
- Output: email subject, body
- Current Implementation: Groq call with detailed prompt
- Database: Stored in `Lead.subject` and `Lead.email_body`

**Task: `intelligence_report`** (via `save_intelligence_report()` in runner.py)
- Input: audit data, score
- Output: Structured intelligence record
- Database: Stored in `IntelligenceReport` table

### 4.2 Pipeline Jobs

**PipelineJob modes**:
- `enrich`: Extract contact info only
- `intelligence`: Website audit only
- `outreach`: Email generation only
- `full`: All three (enrich + audit + outreach)

**Workflow State** (from `backend/runner.py`):
- Stored in `lead_ids_json` and `completed_ids_json` (JSON arrays)
- Job claiming via `claimed_at` + `claim_token` (distributed task claiming)
- Status transitions: queued → running → paused/stopped/completed/failed

---

## 5. Services Layer

### 5.1 AI Entry Points (backend/services.py)

**`ai(prompt, system, retries)`** - Main AI function
- Currently routes to `ai_with_fallback()` from `ai_provider.py`
- Falls back to Groq direct call if no multi-provider chain available
- Returns (success: bool, content: str)

**`audit_site(website, business_name, category)`** - Website intelligence
- Fetches website HTML
- Extracts structure, tech stack, security headers
- Calls AI for pain point analysis
- Returns dict with score, pain_points, recommendations, insights

**`enrich_site(website, business_name)`** - Contact enrichment
- Web scraping (not AI-driven)
- Regex extraction for email/phone
- Returns dict with email, phone

**`generate_outreach_email(...)`** - Email generation
- Calls AI with structured prompt
- Returns (success, subject, body)

---

## 6. Task Runners & Background Jobs

### 6.1 Backend Runner (backend/runner.py)

**Key Functions**:
- `launch_scrape_jobs(specs)` - Queue Google Maps scraping
- `launch_pipeline_job(lead_ids, mode, campaign_id)` - Queue AI pipeline
- `resume_pipeline_job(job_id)` - Resume paused pipeline
- `pause_pipeline_job(job_id)` - Pause running pipeline
- `stop_pipeline_job(job_id)` - Stop pipeline permanently
- `mark_stale_jobs_failed()` - Cleanup abandoned jobs
- `save_intelligence_report(session, lead_id, audit_data, score)` - Store results

**Concurrency Control**:
- Global worker threads: `MAX_WORKERS` (default 4)
- Per-task AI worker threads: `AI_WORKERS` (default 2)
- Claim-based locking: `claimed_at` + `claim_token` to prevent duplicate processing

---

## 7. Frontend & Routes

### 7.1 Main Pages (Jinja2 Templates)

- `/` - Dashboard
- `/sources` - Google Maps scraper
- `/leads` - Lead database
- `/enrichment` - Contact enrichment runner
- `/intelligence` - Website audit & intelligence reports
- `/outreach` - Email generation & export
- `/campaigns` - Campaign management
- `/settings` - Settings (not fully implemented)

### 7.2 API Endpoints

**AI Control**:
- `GET /api/ai/providers` - List providers/keys/models
- `GET /api/ai/stats` - Usage statistics
- `POST /api/ai/model/{model_id}/toggle` - Enable/disable model
- `POST /intelligence/run` - Single-lead audit
- `POST /api/intelligence/lead/{lead_id}/run` - JSON API for audit

**Pipeline Control**:
- `GET /api/pipeline` - Pipeline job status
- `POST /pipeline/run` - Launch AI pipeline
- `POST /pipeline/{job_id}/{action}` - Control job (pause/resume/stop)

---

## 8. Environment Variables

**Current Configuration**:
```
DATABASE_URL=sqlite:///./data/leadpilot.db
LEADPILOT_ENCRYPTION_KEY=tdiMBPUDDdAkkt26O07GF8AVUbNBhVjCoWefHtTggHY=
GROQ_API_KEY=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
GROQ_MODEL=openai/gpt-oss-120b
SERPER_API_KEY=9b9b2fd028743a3357f75fb134361c36ba379c93
COMPANY_NAME=WebCoir
SMTP_ENV_ENABLED=true
SMTP_ENV_HOST=smtp.gmail.com
SMTP_ENV_PORT=587
SMTP_ENV_ENCRYPTION_TYPE=starttls
SMTP_ENV_USERNAME=amanwebcoir@gmail.com
SMTP_ENV_PASSWORD=[redacted]
SMTP_ENV_SENDER_EMAIL=amanwebcoir@gmail.com
SMTP_ENV_SENDER_NAME=LeadPilot Local Test
```

---

## 9. Dependencies

**Current requirements.txt**:
- fastapi>=0.115, uvicorn
- sqlalchemy>=2.0, python-multipart
- jinja2>=3.1, python-dotenv
- requests, beautifulsoup4, pandas, openpyxl
- groq>=0.11, openai>=1.30 (OpenAI SDK)
- cryptography>=42.0 (key encryption)
- pydantic>=2.7 (data validation)
- langchain-core>=0.3, langchain-groq>=0.2, langgraph>=0.2 (workflow framework)

---

## 10. Testing Infrastructure

### 10.1 Test Files

**`tests/test_ai_provider.py`** - 500+ lines
- Tests error classification, cooldowns, fallback chain
- Mocks OpenAI client, uses in-memory SQLite DB
- Validates key/model filtering, health status tracking
- Tests environment vs. database provider slots
- Backward compatibility with legacy `ai()` function

**Other Integration Tests**:
- `test_email_service.py` - SMTP/email queue logic
- `test_pipeline_recovery.py` - Job claiming & resumption
- `test_lead_quality.py` - Lead deduplication
- `test_unified_inbox.py` - Inbox aggregation
- etc.

### 10.2 Mocking Strategy

- In-memory SQLite for DB tests (no production data touched)
- `unittest.mock.patch` for external API calls (OpenAI, Groq, etc.)
- Encryption key pre-set in test environ to avoid random key generation
- Database mocking: `pytest.fixture` with `conftest.py`

---

## 11. Data Flow: Lead → Intelligence Report

```
1. Create Campaign → ScrapeJob (via Google Maps)
   └─ Leads created with basic info (name, category, email, phone, website)

2. Run Pipeline (intelligence mode) → PipelineJob
   └─ For each lead:
      a. fetch lead.website
      b. audit_site(website) → AI call
      c. Store results in Lead (pain_points, score)
      d. Create/update IntelligenceReport row

3. Run Pipeline (outreach mode) → PipelineJob
   └─ For each lead:
      a. fetch Lead.pain_points & Lead.recommendations
      b. generate_outreach_email() → AI call
      c. Store results in Lead (subject, email_body)

4. Export or Send
   └─ Read from Lead.email, Lead.subject, Lead.email_body
   └─ Create EmailCampaign & EmailQueue entries
   └─ Send via SMTP (background runner)
```

---

## 12. Known Issues & Limitations

1. **Single AI Provider in Production**: Only Groq is configured. No fallback.
2. **No Cost Guard**: No spending limits enforced. All API calls are assumed free-tier.
3. **No Paid Provider Blocking**: Environment variable `AI_ALLOW_PAID` exists in architecture but not enforced at call sites.
4. **No Quota Tracking by Provider**: Only per-key/model health stored. No token or cost tracking per provider.
5. **No LangGraph Integration**: Workflows are imperative, not graph-based. No checkpoint recovery.
6. **Email Sending Not Mocked in Tests**: May hit real SMTP server if tests fail.
7. **No Health Dashboard**: Provider health exists in DB but not exposed in settings UI.
8. **Limited Task Routing**: No sophisticated model selection based on task complexity or cost.

---

## 13. Preservation Requirements

**Must NOT Delete**:
- `backend/db.py` - Core database configuration
- `backend/ai_provider.py` - Already sophisticated provider manager
- `backend/ai_models.py` - Provider/key/model schema
- `app.py` - Main application file
- `backend/runner.py` - Job scheduling logic
- `backend/services.py` - Domain logic (web scraping, email generation)
- `backend/email_*.py` - Email campaign & SMTP logic
- Database: `data/leadpilot.db` (user data)
- Templates and static files

**Can Augment**:
- Database schema (additive migrations only)
- Services with new AI routing functions
- New tables for cost tracking, quota management, workflow state

---

## 14. Implementation Gaps (What Needs to Be Built)

1. **Provider Adapters** - Modular providers for Ollama, Groq, Gemini, OpenRouter, Grok, HF
2. **Central AI Router** - Task-based model selection with cost/speed tradeoffs
3. **Cost Guard** - Enforce `AI_ALLOW_PAID=false` and `MAX_DAILY_AI_SPEND_USD=0`
4. **Quota Manager** - Token usage tracking, daily/monthly limits per provider
5. **Provider Health Manager** - Real-time health checks, automatic failover
6. **LangChain/LangGraph Integration** - Graph-based workflows with checkpoints & recovery
7. **AI Manager Dashboard** - Settings page UI for provider management, usage stats
8. **Comprehensive Test Suite** - Mocked tests for all new components
9. **Migration Scripts** - Zero-downtime schema migrations

---

## 15. Summary

**Current State**: LeadPilot has a **sophisticated but underutilized** multi-provider AI architecture. The foundation (`ai_provider.py`, `ai_models.py`) is production-ready but only Groq is configured. No cost guards, quota tracking, or workflow state recovery.

**Next Steps**: Build the remaining layers (cost guard, quota manager, provider health checks, LangGraph integration, dashboard UI) to realize the full multi-provider vision while maintaining zero-cost operation.

**Risk Assessment**: LOW - Existing code is well-structured, test coverage exists, and the multi-provider foundation can be extended without rewriting core logic.
