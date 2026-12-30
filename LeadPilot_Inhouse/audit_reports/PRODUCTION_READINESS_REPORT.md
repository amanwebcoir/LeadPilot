# LeadPilot In-house Production Readiness Report

## Executive decision

**C. NOT READY FOR PRODUCTION**

This audit verified a number of isolated code paths and database behaviors, but found critical security exposure and broken recovery/delivery paths. One existing test fails. Live provider behavior, production configuration, and application-level load targets were not verified. Do not expose this application to the public internet or enable real sending until the blockers in [DEPLOYMENT_BLOCKERS.md](./DEPLOYMENT_BLOCKERS.md) are addressed and retested.

## Scope and safety

- Audited the existing FastAPI, Jinja2, SQLAlchemy, and SQLite application; did not rebuild it or change application logic.
- Did not read or modify `.env` values, make paid API calls, send email, or intentionally modify the configured database. Database inspection was read-only and limited to schema/integrity checks.
- Existing pytest tests ran against their isolated temporary database. Browser smoke testing used an isolated temporary database and did not contact external providers.
- Stopped the isolated browser server and removed only its exact temporary SQLite, WAL, and SHM files after testing.
- Final Git status reports untracked `data/leadpilot.db-wal` and `data/leadpilot.db-shm` sidecars. Their provenance/open-handle status is unknown, so they were preserved and not checkpointed or deleted.
- The repository had pre-existing changes outside this audit scope; they were left untouched.

## Completion scoring

The feature matrix tracks 57 independently auditable requirements. Completion is **verified PASS rows / all tracked rows**; PARTIAL, FAIL, BLOCKED, and NOT TESTED receive no completion credit. The result is **25 / 57 = 43.9% verified completion**. This is a checklist completion measure, not a probability of safe deployment.

| Status | Count |
|---|---:|
| PASS | 25 |
| FAIL | 12 |
| PARTIAL | 11 |
| BLOCKED | 5 |
| NOT TESTED | 4 |
| **Total** | **57** |

| Module | PASS / tracked | Completion |
|---|---:|---:|
| Authentication and security | 2 / 8 | 25% |
| Lead generation | 4 / 7 | 57% |
| Lead enrichment | 1 / 3 | 33% |
| AI and intelligence | 2 / 7 | 29% |
| Email and campaigns | 5 / 9 | 56% |
| Pipeline and workflow | 1 / 5 | 20% |
| Dashboard and frontend | 4 / 6 | 67% |
| Database | 4 / 6 | 67% |
| Configuration and deployment | 2 / 6 | 33% |

The matrix is the source of truth for item-by-item statuses and supporting evidence: [FEATURE_COMPLETION_MATRIX.md](./FEATURE_COMPLETION_MATRIX.md).

## Architecture and feature inventory

| Area | Discovered implementation |
|---|---|
| Entry point and HTTP routes | [`app.py`](../app.py) creates the FastAPI application, renders pages, and contains most HTML/API routes in one module. |
| Business services | [`backend/services.py`](../backend/services.py) implements Serper Maps scraping, website fetching/enrichment, and website intelligence. [`backend/email_outreach.py`](../backend/email_outreach.py) generates outreach content and queues campaigns. |
| Workers and workflows | [`backend/runner.py`](../backend/runner.py) runs scrape and pipeline jobs in process-local thread pools. [`backend/email_runner.py`](../backend/email_runner.py) and [`backend/services_tracking/background_scheduler.py`](../backend/services_tracking/background_scheduler.py) run email and follow-up work. |
| AI | `backend/ai/`, [`backend/ai_provider.py`](../backend/ai_provider.py), and [`backend/ai_models.py`](../backend/ai_models.py) implement provider selection, structured output, usage/cost tracking, and database-backed configuration. |
| Email and inbox | [`backend/email_service.py`](../backend/email_service.py), `backend/email_models.py`, `backend/automation_models.py`, and `backend/services_tracking/` implement SMTP, queueing, inbox/reply tracking, and follow-up schedules. |
| Database and migrations | [`backend/db.py`](../backend/db.py) defines SQLite engine settings, ORM models, indexes, and additive schema upgrades; there is no separate migration directory. |
| Frontend | `templates/` contains 12 Jinja templates; `static/` contains 2 files. JavaScript for dynamic UI behavior is also embedded in templates. |
| Tests and scripts | `tests/` contains the existing pytest suite. `scripts/` includes the synthetic database benchmark and operational scripts. |
| Configuration and deployment | [`requirements.txt`](../requirements.txt), `.env` (present, values intentionally not examined), `.gitignore`, and `setup_encryption_key.py` were found. No Docker/container or production deployment guide/configuration was found in the application directory. |
| Specs and generated verification notes | `.kiro/` and root-level `VERIFICATION_*` files are present; they do not substitute for deployment configuration or passing tests. |

## Important evidence and blockers

### Critical security

1. **No authentication or authorization.** [`tests/test_no_authentication.py`](../tests/test_no_authentication.py) explicitly verifies that login/logout routes, authentication middleware, and session middleware are absent, and that pages and APIs work without login. The public route surface includes AI key management, SMTP sender management, campaign controls, queue processing, and administrative operations in [`app.py`](../app.py). This exposes sensitive configuration and sending operations to anyone who can reach the service.
2. **Stored XSS sinks.** [`templates/settings.html`](../templates/settings.html) interpolates provider/sender data into `innerHTML`; the SMTP CSV-import endpoint is also public. [`templates/outreach.html`](../templates/outreach.html) interpolates recipient/subject data into generated HTML. Data persisted from public inputs can therefore reach an executable HTML context. No exploit was sent; the finding is based on source tracing.
3. **No CSRF protection.** The authentication regression test confirms no CSRF token or session cookie is present. State-changing routes have no authenticated request boundary or CSRF token/Origin defense.

### High-impact workflow and email defects

- [`backend/runner.py`](../backend/runner.py) appends every pipeline lead to `completed_ids_json`, including failed leads. [`resume_pipeline_job`](../backend/runner.py) excludes those IDs and reports that the job has already finished, so failed leads cannot be recovered by resume.
- Follow-up approval in [`backend/services_tracking/unified_inbox.py`](../backend/services_tracking/unified_inbox.py) resets a row to `scheduled`. The due processor in [`backend/services_tracking/followup_service.py`](../backend/services_tracking/followup_service.py) can put it back into `awaiting_approval`; when approval is disabled, it only increments `ready_to_send`. No delivery queue handoff exists in that path.
- The bulk campaign generator calls [`auto_generate_email_for_lead`](../backend/email_outreach.py), whose implementation explicitly identifies itself as a placeholder and produces generic copy rather than AI-personalized content.
- The pipeline can create an outreach draft, but it is not an end-to-end delivery pipeline that queues and sends that draft. Campaign queue APIs/workers are separate.
- Scrape target input is parsed without a hard maximum in [`app.py`](../app.py); [`backend/services.py`](../backend/services.py) calculates the number of Serper pages from the requested limit. With the public endpoint, an unbounded target can create quota and resource exposure.

### Tests and runtime verification

- Full existing pytest suite: **344 passed, 1 failed, 10 subtests passed**. The failure is `tests/test_wo_intelligence.py::test_website_audit_reports_the_model_that_succeeded`: expected `groq/fallback-model`, received an empty `model_used`.
- Python syntax parsing: **79 source files passed**.
- `pip check`: **no broken requirements reported**.
- Temporary TestClient smoke checks: **9 pages and 7 selected APIs returned HTTP 200**.
- Rendered JavaScript: **8 blocks passed `node --check`**. Browser smoke checks across the nine pages reported no console/page errors. At 375px viewport, eight pages had no horizontal overflow; `/settings` overflowed (491px scroll width vs 360px client width).
- Read-only database check: **30 modeled tables matched SQLAlchemy metadata**, no missing columns/tables, SQLite `integrity_check=ok`, WAL active, and zero foreign-key violations. Migration versions 1–7 were present. These checks do not constitute a backup/restore or production concurrency test.
- Safe synthetic SQLite benchmark: 1k/5k/10k rows with 10/20 workers completed without missed rows or operation errors. This is database-only synthetic evidence, not an application HTTP/load test; it does **not** verify 1,000–5,000 requests/day or 10–20 concurrent end-to-end operations.

Full evidence and limitations are in [TEST_EXECUTION_REPORT.md](./TEST_EXECUTION_REPORT.md).

## External integrations and production constraints

No live Serper, Groq, Ollama, SMTP, or IMAP requests were made. Provider credentials and `.env` values were not inspected. Their production availability, authentication, quota behavior, and delivery/reply correctness therefore remain BLOCKED or NOT TESTED, not PASS. No real recipient was contacted.

The SQLite and mocked tests cover useful units of behavior, including queue claims, retries, and pause boundaries. A send already inside SMTP may still finish after a stop request; the tests intentionally preserve that in-flight result. This is not an instantaneous cancellation guarantee.

## Recommendation

**C. NOT READY FOR PRODUCTION.** Critical public access and stored-XSS risks, broken pipeline failure recovery, broken follow-up delivery, a failing test, incomplete campaign personalization, and unverified production integrations/capacity prevent a production deployment. No production logic was changed during this audit. Fixes should begin only after user approval.
