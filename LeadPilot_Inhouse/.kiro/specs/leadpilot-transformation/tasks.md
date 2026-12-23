# LeadPilot Transformation Tasks

- [x] **Phase 1: Project Discovery & Kiro Specifications**
  - [x] Inspect project tree, `app.py`, `backend/`, `templates/`, `tests/`
  - [x] Run baseline test suite (`155 passed`)
  - [x] Create `requirements.md`, `design.md`, and `tasks.md`
- [x] **Phase 2: Dependencies**
  - [x] Update `requirements.txt` with `pydantic`, `langchain-core`, `langchain-groq`, `langgraph`
- [x] **Phase 3: Additive Database Models & Migrations (v4)**
  - [x] Add `WorkflowCheckpoint`, `EmailReply`, `InboxSyncState`, `FollowUpSchedule` models in `backend/automation_models.py`
  - [x] Add additive migration v4 in `backend/db.py` (`email_queue.approval_status`)
- [x] **Phase 4: LangChain Groq Integration (`backend/ai/`)**
  - [x] Create `output_schemas.py` with Pydantic models
  - [x] Create `prompts.py` with structured prompt templates
  - [x] Create `groq_client.py` with Groq-primary LangChain integration and error handling
- [x] **Phase 5: LangGraph Persistent Workflow (`backend/workflows/`)**
  - [x] Create `state.py` (secret sanitization)
  - [x] Create `routing.py` with conditional routing rules
  - [x] Create `checkpoints.py` backed by SQLite
  - [x] Create `graph.py` orchestrating Lead Discovery → Follow-up Scheduling
- [x] **Phase 6: Reply Tracking & Follow-up Automation (`backend/services_tracking/`)**
  - [x] Create `reply_tracker.py` (IMAP status + dedup + Groq/LangChain classification + auto-cancel follow-ups)
  - [x] Create `followup_service.py` (configurable delay, max count cap, auto-cancel)
- [x] **Phase 7: Unified Lead Intelligence & Modern Audit Report UI**
  - [x] Simplify `app.py` navigation (`NAV`) to 5 non-technical items
  - [x] Upgrade `templates/intelligence.html` with score cards and expandable Audit Report sections
- [x] **Phase 8: Outreach Studio & API Endpoints**
  - [x] Add API endpoints for `/api/inbox/status`, `/api/replies`, `/api/followups`, `/api/workflows/checkpoints`
- [x] **Phase 9: Tests & Verification**
  - [x] Add `tests/test_transformation_workflows.py` covering LangChain schemas, LangGraph routing/checkpoints, reply tracking, and follow-ups
  - [ ] Confirm full pytest suite passes
- [ ] **Phase 10: Documentation & Packaging**
  - [ ] Summary report delivered to user

## Email Integration Progress Checklist
- [x] **SMTP Integration** (`backend/email_queue.py` → `record_outbound_message()`) — wired inside best-effort block after commit; preserves send outcome & avoids duplicate sends.
- [x] **IMAP Background Synchronization** (`backend/services_tracking/imap_sync.py`) — `sync_account_imap()` & `sync_all_enabled_imap_accounts()` implemented with `Message-ID` / `In-Reply-To` / `References` matching, `InboxSyncState` UID checkpointing, and duplicate prevention. Verified by `tests/test_email_integrations.py` (`2 passed`).
- [x] **Automatic Follow-Up Processing** (`backend/services_tracking/followup_service.py`) — `process_due_followups()` implemented with Groq/LangChain copy generation, manual approval default (`awaiting_approval`), campaign pause check, `SMTPQuotaPause` respect, and cancellation on reply/unsubscribe/bounce. Verified by `tests/test_email_integrations.py` (`2 passed`).
- [x] **Background Scheduler Wiring** — `backend/services_tracking/background_scheduler.py` wired into `app.py` startup/shutdown alongside `start_email_worker()` / `stop_email_worker()`. Prevents duplicate threads and overlapping cycles via locks and `threading.Event`.
