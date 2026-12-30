# Deployment Blockers

**Deployment status: blocked.** This list is the minimum set of issues that must be addressed before a production deployment can be considered.

| Priority | Blocker | Evidence / required exit condition |
|---|---|---|
| CRITICAL | No authentication or authorization | Login/logout and auth/session middleware are absent; unauthenticated clients can reach sensitive APIs. Add route-wide authentication/authorization and tests proving anonymous access is rejected. See [SEC-01](./BUGS_AND_SECURITY_FINDINGS.md#sec-01--no-authentication-or-authorization-on-application-routes). |
| CRITICAL | Stored XSS | Untrusted API/CSV values are rendered through `innerHTML` without escaping. Replace unsafe insertion and add regression/browser tests for hostile values. See [SEC-02](./BUGS_AND_SECURITY_FINDINGS.md#sec-02--stored-xss-through-unescaped-dynamic-html). |
| HIGH | Failed pipeline leads cannot be resumed | Failed IDs are still recorded as completed. Correct durable success/failure tracking and prove failed leads retry exactly once. |
| HIGH | Follow-up emails are not queued | Approval/scheduler state loops or reports ready without queue creation. Demonstrate approval and auto-approval both produce one durable queue item and a mock send. |
| HIGH | Pipeline does not hand drafts to delivery | Define the approval boundary and verify the intended pipeline-to-queue behavior with duplicate protection. |
| HIGH | Bulk campaign generation is a generic placeholder | Replace or accurately relabel fixed generic output; test actual personalization and safe structured AI output before claiming AI-generated outreach. |
| HIGH | Unbounded public lead scraping | Add authentication, rate/quota protection, and a hard target limit; test boundaries and concurrent requests. |
| HIGH | Existing full test suite has a failure | Fix model attribution and rerun the complete suite; require zero failed critical tests. |
| HIGH | Production deployment/health configuration is missing | Supply a repeatable production startup/deployment configuration, health/readiness check, worker lifecycle strategy, and operational logging/monitoring. |
| BLOCKED | Production credentials and required environment configuration are unverified | `.env` values were intentionally not read. Validate required secrets/provider/sender configuration through a secure, non-disclosing deployment check before release. |
| BLOCKED | Live provider and mailbox behavior is unverified | No paid AI/Serper call, live SMTP delivery, or IMAP login was performed. Validate with approved test accounts/mocks first; live production checks require explicit authorization and safe recipients. |
| BLOCKED | Target throughput and concurrency are unverified | SQLite-only synthetic measurements do not prove 1,000–5,000 API requests/day or 10–20 concurrent operations. Run a representative isolated HTTP/worker load test with external services mocked. |
| MEDIUM | Campaign stop is not instantaneous for an in-flight SMTP operation | New work is blocked, but SMTP already underway may complete. Document this boundary and verify accurate UI/status reporting. |
| MEDIUM | Duplicate pipeline submissions are not idempotent | Add an idempotency/active-job policy and concurrent duplicate-launch tests. |
| MEDIUM | Mobile settings page overflows | Fix horizontal overflow at 375px and retest the page. |
| MEDIUM | Migration rollback/restore procedure is not verified | Document and rehearse recovery on a disposable database before production migrations. |

## Release gate

Do not deploy until all CRITICAL and HIGH items above have verified fixes, the existing full test suite is green, production configuration has been validated without exposing secrets, and all previously blocked required integrations and workload assumptions have a documented verification result. No code fixes were made during this audit; implementation should wait for user approval.
