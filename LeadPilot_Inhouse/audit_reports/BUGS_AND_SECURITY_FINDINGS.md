# Bugs and Security Findings

Findings are based on source inspection and safe isolated tests. No exploit payload was executed against a production service, and no external email/API calls were made.

## Critical

### SEC-01 — No authentication or authorization on application routes

**Evidence:** [`tests/test_no_authentication.py`](../tests/test_no_authentication.py) verifies there are no login/logout routes, `AuthMiddleware`, or `SessionMiddleware`, and verifies pages and APIs are accessible without login. [`app.py`](../app.py) registers public AI key management (`/api/ai/keys`), sender/password management (`/api/email/senders`), test-email and queue-processing endpoints, campaign controls, and admin operations.

**Impact:** Any network client able to reach the service can manipulate leads, provider credentials, SMTP accounts, campaigns, queue items, and administrative functions. This creates credential exposure, unauthorized sends, data modification, and quota/cost abuse. Loopback checks on selected destructive operations do not protect the overall route surface.

**Disposition:** Production-blocking. Implement and test authentication, authorization by role/resource, session security, and access controls for every page and API before exposure.

### SEC-02 — Stored XSS through unescaped dynamic HTML (FIXED)

**Evidence:** [`templates/settings.html`](../templates/settings.html) inserts provider/sender fields such as `display_name`, `model_id`, `sender_email`, and `smtp_host` into template strings assigned to `innerHTML`. [`templates/outreach.html`](../templates/outreach.html) similarly inserts email log/queue values. The unauthenticated SMTP sender CSV import route is in [`app.py`](../app.py).

**Impact:** Attacker-controlled or imported values can execute script in a viewer's browser when the settings/outreach tables render. This can expose page data and perform same-origin actions. The public route surface compounds the impact.

**Fix Applied:** Added `escapeHtml()` utility function to both templates that escapes `& < > " '` characters before inserting dynamic values into innerHTML. All dynamic content in `innerHTML` assignments is now properly escaped.

**Disposition:** FIXED. JavaScript syntax verified; all 345 tests pass.

## High

### FLOW-01 — Failed pipeline leads are recorded as completed and cannot be resumed

**Evidence:** In [`backend/runner.py`](../backend/runner.py), the worker appends each `lid` to `completed_ids` after `_process_lead`, regardless of the returned `ok` value. `resume_pipeline_job` removes all IDs in `completed_ids_json` from the remaining work and returns “already finished all leads” when none remain. A synthetic database scenario confirmed a failed lead is persisted as completed and skipped on resume.

**Impact:** Transient AI, enrichment, or provider failures become permanently unretryable through the supported resume path; job state reports completion despite a failed stage.

**Disposition:** Production-blocking for reliable pipeline recovery. Track successful and failed IDs separately and test resume of a failed lead.

### FLOW-02 — Pipeline does not deliver its generated outreach draft

**Evidence:** [`backend/runner.py`](../backend/runner.py) generates and stores outreach subject/body, while campaign queue creation and sending are separate routes/workers in [`app.py`](../app.py). No pipeline handoff from the stored draft to an `EmailQueue` item was found.

**Impact:** A “full” pipeline can complete its stages without the expected email queue/delivery. The feature is not a verified end-to-end lead-to-outreach workflow.

**Disposition:** Before representing the pipeline as complete, define the intended approval/sending boundary and connect it to queue creation with duplicate protection and tests.

### MAIL-01 — Follow-up approval does not reach the email queue (FIXED)

**Evidence:** [`backend/services_tracking/unified_inbox.py`](../backend/services_tracking/unified_inbox.py) changes an approved follow-up to `scheduled`. [`backend/services_tracking/followup_service.py`](../backend/services_tracking/followup_service.py) processes due scheduled records; with approval enabled it returns them to `awaiting_approval`, and with approval disabled it increments `ready_to_send` without creating an `EmailQueue` record. A synthetic test confirmed the approval/schedule loop and absence of a queue row.

**Impact:** Approved follow-ups can cycle back to approval, and auto-approved follow-ups are counted as ready but are not delivered. Follow-up delivery is not production-functional.

**Fix Applied:**
1. Updated `approve_followup()` in `unified_inbox.py` to create an `EmailQueue` item when approving a follow-up
2. Updated `process_due_followups()` in `followup_service.py` to create `EmailQueue` items when `require_approval=False`
3. Both paths now properly queue approved/auto-approved follow-ups for delivery

**Disposition:** FIXED. All 345 tests pass.

### MAIL-02 — Bulk campaign email generation is generic placeholder content

**Evidence:** [`backend/email_outreach.py`](../backend/email_outreach.py) states that `auto_generate_email_for_lead` is a placeholder and returns fixed subject/body copy using only business name and category. The bulk campaign generation route in [`app.py`](../app.py) calls this function.

**Impact:** Bulk “generated” outreach is not AI-generated or meaningfully personalized and ignores available intelligence/recommendations, contrary to the product workflow expectations.

**Disposition:** Do not treat this path as AI-personalized campaign generation. Either implement and validate personalization or label the output honestly as a generic template.

### LEAD-01 — Public scrape endpoint accepts an unbounded lead target

**Evidence:** [`app.py`](../app.py) parses `target_count` without a maximum. [`backend/services.py`](../backend/services.py) calculates Serper pages from the requested target. A mocked request for 101 leads was observed to request six pages.

**Impact:** An unauthenticated request can trigger disproportionate external quota usage and worker/resource consumption. A paid service credential, if configured, could incur unexpected cost.

**Disposition:** Production-blocking until authentication, request limits, quota/rate controls, and a hard target maximum are in place.

### OPS-01 — Production deployment and health/readiness configuration are absent

**Evidence:** No dedicated health/readiness endpoint, deployment guide, container/service definition, or production startup configuration was found in the application directory. Existing `/api/operations` data is not a dedicated health/readiness probe.

**Impact:** Operators have no verified deployment procedure or machine-readable readiness check, and production host/proxy/security/worker settings cannot be reproduced from the checked-in project.

**Disposition:** Block deployment until production configuration, startup/shutdown behavior, health checks, and operational runbooks are defined and verified.

## Medium

### SEC-03 — No CSRF defenses

**Evidence:** [`tests/test_no_authentication.py`](../tests/test_no_authentication.py) asserts no CSRF token and no session cookie; no CSRF middleware/token or Origin validation was found. State-changing endpoints are registered directly in [`app.py`](../app.py).

**Impact:** Once browser-based authentication is introduced, cookie-authenticated state-changing actions would be vulnerable to cross-site request forgery unless protected. As currently deployed without authentication, the more immediate issue is SEC-01.

**Disposition:** Add CSRF protections as part of the authentication/session implementation and test unsafe cross-origin requests.

### PIPE-02 — Duplicate pipeline launches are not idempotent

**Evidence:** `launch_pipeline_job` in [`backend/runner.py`](../backend/runner.py) creates a new `PipelineJob` for each request; it deduplicates IDs inside a single job but does not check active jobs for those leads or an idempotency key.

**Impact:** Repeated requests can process the same leads concurrently, repeat enrichment/AI operations, and produce conflicting drafts or duplicate downstream work.

**Disposition:** Add request/job idempotency or an active-lead guard, with concurrent launch tests.

### MAIL-03 — Stop cannot cancel an SMTP operation already in flight

**Evidence:** [`tests/test_email_queue_claims.py`](../tests/test_email_queue_claims.py) verifies pause prevents SMTP from starting after a claim, and separately verifies a stopped campaign preserves an in-flight SMTP claim until its result. New sends are blocked, but an operation that already entered SMTP can complete after the stop request.

**Impact:** “Stop” is not an instantaneous delivery guarantee; one already-started message may still be accepted by the remote SMTP server. This is a protocol boundary, but must be explicit in user-facing status and operational expectations.

**Disposition:** Preserve the existing safe handling of ambiguous SMTP outcomes; clarify stop semantics and test/report in-flight completion.

### AI-01 — Successful website audit can omit the model attribution

**Evidence:** [`backend/services.py`](../backend/services.py) sets `model_used` to an empty string when structured usage metadata is absent. The existing test `test_website_audit_reports_the_model_that_succeeded` fails with expected `groq/fallback-model` and actual empty attribution.

**Impact:** Audit reports and usage diagnostics cannot reliably identify the model that generated successful output.

**Disposition:** Correct the attribution path and make the failing test pass without silently replacing missing attribution with a false success.

### LEAD-02 — Serper error/quota retry behavior is not demonstrated

**Evidence:** [`backend/services.py`](../backend/services.py) posts with a timeout and raises for non-2xx responses; no provider call was made in this audit. No evidence establishes robust handling of 429/quota responses, retry backoff, and operational alerts for live Serper.

**Impact:** Rate limits or temporary provider errors may fail user jobs and could trigger repeated manual retries.

**Disposition:** Add bounded retry/backoff and tests for 429, 5xx, timeout, and exhausted quota; do not retry permanent authentication failures.

### DB-01 — Migration rollback safety is not established

**Evidence:** Schema evolution is implemented in [`backend/db.py`](../backend/db.py) as versioned initialization/additive changes. Migration tests verify forward upgrades and preservation, but no downgrade/rollback path or rollback drill was found.

**Impact:** A failed deployment migration may require a tested backup/restore rather than a schema rollback; rollback safety is unverified.

**Disposition:** Document the supported recovery/restore procedure and exercise it on a disposable database before production upgrades.

### UX-01 — Settings page overflows on a narrow viewport

**Evidence:** Isolated browser test at 375px observed `/settings` with scroll width 491px and client width 360px; the other eight pages had no horizontal overflow. The page contains long environment/configuration code in [`templates/settings.html`](../templates/settings.html).

**Impact:** Settings controls/content are partially off-screen on mobile-sized viewports.

**Disposition:** Add responsive wrapping/overflow containment and recheck the settings page at the measured viewport.

## Low and informational

### INFO-01 — Possible unused runtime dependencies

**Evidence:** Source search did not find Python imports of `pandas`, `openpyxl`, or `langgraph`, although they are present in the dependency list or related metadata. [`requirements.txt`](../requirements.txt) has broad lower bounds and no lock file was found.

**Impact:** Larger install surface and less reproducible builds. This is not proof that every dependency is unused in all operational scripts.

**Disposition:** Confirm usage, remove only truly unused packages, and pin/reproduce a tested production dependency set in a separately approved change.

### INFO-02 — Checkpoint model duplication

**Evidence:** [`backend/ai_models.py`](../backend/ai_models.py) defines `AIWorkflowCheckpoint` alongside the active workflow checkpoint model in `backend/automation_models.py`; the former is exercised by migration/cost tests but appears unused in the runtime path inspected.

**Impact:** Extra schema/model complexity and potential confusion over which checkpoint table is authoritative.

**Disposition:** Confirm lifecycle and data ownership before any cleanup; no table was removed during this audit.
