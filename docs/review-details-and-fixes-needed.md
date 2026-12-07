# Texol CRM production review details and fixes needed

**Status on 26 November 2026.**
The critical and high-priority fixes were implemented for a restricted test release and verified locally.
The hardening is based on `0957c97` and includes three migrations for the restricted release.
Build from the revision that contains this handoff.

## Before inviting testers

1. Use a clean Ubuntu 26.04 VPS and synthetic data in a fresh PostgreSQL database.
   Restrict the site and API to a VPN or tester IP allowlist.
   Leave AI, call audio, Telegram and public lead intake disabled for the first test.
2. Rotate credentials that the compromised host could access, including SSH, database, signing, deployment and provider credentials.
   Revoke the previously committed SMTP credential at its provider if it was issued.
3. Rehearse the three migrations on PostgreSQL, create an admin with `createsuperuser`, and provision individual tester accounts.
   Verify TLS, nginx access restrictions and private upstreams.
   Smoke-test lead visibility using two executive accounts, the manager-only transition to Won, and 404 responses from disabled routes and public media paths.
4. Load-test the 1 GB VPS and verify a database backup and restore before relying on the instance.
   PostgreSQL migrations, live nginx and Certbot behavior, resource capacity and external provider delivery **need verification**.

See the [test deployment runbook](deployment.md).
Keep the release private and use synthetic data while the production work below is open.

## Pending for the developer before public production

The IDs match the original review.
Code references point to the hardened revision.

### Security and access

- **M1 and H11 follow-up - JWT revocation and browser storage.**
  Password changes and resets leave existing refresh tokens usable, and the SPA still stores both tokens in local storage.
  Revoke refresh tokens on password change or reset, validate token ownership on logout, and move refresh credentials to Secure, HttpOnly cookies with CSRF controls.
  Add server-side session versioning if immediate access-token revocation is required.
  See `backend/accounts/views.py:68`, `backend/accounts/views.py:258` and `frontend/src/context/AuthContext.jsx:38`.
- **M3 and H4 follow-up - Abuse limits and recovery timing.**
  Recovery now limits attempts and resends and returns a uniform response body.
  Login and public intake still rely on broad process-local throttles, and synchronous recovery email can reveal account eligibility by timing when configured.
  Add edge limits and durable per-account attempt budgets, and decouple recovery mail delivery from the response.
  See `backend/config/settings.py:197`, `backend/accounts/views.py:215` and `backend/leads/views_public.py:47`.
- **M4 - Staff, customer and export permissions.**
  Executives can read the full staff and customer directories and export scoped records despite the documented export restriction.
  Enforce manager/admin permissions for export and management, expose a minimal staff directory for collaboration, and agree on customer visibility.
  See `backend/accounts/views.py:86`, `backend/customers/views.py:13` and `backend/reports/views.py:299`.
- **M5 - Organization isolation.**
  Manager and admin permissions are instance-wide.
  Use one CRM instance per organization until organization scoping covers the API, integrations and background work.
  See `backend/accounts/models.py:34` and `backend/leads/permissions.py:11`.
- **M6 - Spreadsheet formula injection.**
  Neutralize formulas in user-controlled CSV cells or export those fields as explicitly typed text.
  See `backend/reports/views.py:352`, `backend/reports/views.py:385` and `backend/reports/views.py:410`.
- **M12 - Sensitive errors and logs.**
  Replace raw exception text in API responses with generic errors and request IDs.
  Redact contact data, provider responses and credentials from operational logs.
  See `backend/common/exceptions.py:50` and `backend/ai/services/ai_provider.py:93`.
- **L1 follow-up - Deployed security headers and diagnostics.**
  Debug diagnostics are gated in code and the runbook includes a content security policy.
  Verify response headers, admin access restrictions and frontend behavior under the CSP after configuring nginx.
  Keep archived demo pages outside the served origin.
  See `backend/config/urls.py:93` and `docs/deployment.md:43`.

### Reliability and data handling

- **M7 - Unbounded queries and responses.**
  Add pagination for pipeline, calendar and call history, incremental chat polling, query deadlines and size-bounded streaming exports.
  See `backend/leads/views.py:1722`, `backend/followups/views_calendar.py:32`, `backend/chat/views.py:112` and `backend/reports/views.py:328`.
- **M8 and H10 follow-up - Uploads, timeouts and memory.**
  Audio now has a 10 MiB cap and signature checks, with private authorized attachment downloads.
  Before enabling audio, validate decoded media in a bounded worker and measure concurrent memory use.
  Stream CSV imports before enforcing row caps, set provider and browser request deadlines, and bound pending browser refresh requests.
  See `backend/ai/audio.py:9`, `backend/leads/views.py:1275` and `frontend/src/api/axios.js:25`.
- **M9 and H8 follow-up - Replay, background delivery and shutdown.**
  AI confirmations are bound to an account and expire, but can be replayed before expiration.
  Use durable single-use claims for AI and Telegram actions and a bounded outbox with idempotent retries and graceful shutdown for email and notifications.
  See `backend/ai/views.py:94`, `backend/telegram_bot/services/telegram_handler.py:539`, `backend/telegram_bot/services/telegram_dispatcher.py:12` and `backend/leads/services/email_service.py:130`.
- **M10 - Reads that write.**
  Customer, stage-task and notification reads can write records or run expensive scans.
  Move work to explicit write paths or bounded, idempotent scheduled jobs.
  See `backend/customers/views.py:57`, `backend/leads/views.py:1645` and `backend/notifications/services/notification_service.py:412`.
- **M11 - Account deletion and partial writes.**
  Prefer deactivation and explicit reassignment, preserve audit and chat history, serialize the last-admin guard across all write paths, and make dependent updates atomic and safe to retry.
  See `backend/accounts/views.py:115`, `backend/accounts/serializers.py:107` and `backend/chat/models.py:11`.
- **M13 - External processing and integration verification.**
  Keep AI and Telegram disabled until data processing and retention are approved, payloads are minimized, and production error handling is verified.
  Audit existing Telegram account links if restoring data from an instance that exposed the simulator.
  See `backend/config/settings.py:29` and `backend/telegram_bot/services/telegram_dispatcher.py:84`.
- **M14 - Reproducible Python dependencies.**
  Lock the resolved Python dependency tree with hashes and rerun advisory checks on the release artifact.
  Verify runtime versions on the Ubuntu image.
  See `backend/requirements.txt:1` and `frontend/package-lock.json:1697`.
- **L2 - Media retention and microphone cleanup.**
  Add an orphaned recording cleanup policy and release microphone tracks and blob URLs on recorder failure and unmount.
  See `backend/ai/models.py:42` and `frontend/src/components/AudioRecorder.jsx:16`.

## Completed locally

| Original finding | Change |
| --- | --- |
| C1 and C2 - Public admin bootstrap and Telegram simulator | Removed both public routes and their implementations. |
| C3 and M2 - Known signing secret and permissive settings | Non-debug startup requires a strong secret. Debug defaults off and CORS and CSRF origins are explicit. |
| H1 and H2 - Default credentials and password fallback | Removed committed credential defaults and demo sign-in, stopped build-time admin creation and AI account creation with shared passwords, and made Django hashing the only password verification path. |
| H3 - Telegram webhook and callbacks | Required a fresh webhook secret, verified the active user and private sender, scoped callback objects, and increased link-code entropy. |
| H4 - Recovery mailbox and codes | Sends only to the account's email, hashes codes, limits attempts and consumes successful codes atomically. |
| H5 - Public lead intake | One guard covers all aliases. Responses are generic and repeat submissions go into a separate inquiry queue. Public intake defaults off. |
| H6 and H7 - Follow-up and stage-task authorization | Scoped linked records and calendar reads. Restricted task management to managers and admins while retaining scoped completion. |
| H8 - AI actions | Scoped lead lookups and required expiring, account-bound confirmations. AI defaults off. |
| H9 and H10 - Relinking and media exposure | Blocked changing the lead on calls and lead products. Protected recording downloads and applied shared upload checks. Call audio defaults off. |
| H11 - Demo XSS | Excluded the demo HTML from the production artifact and removed simulator links. |
| H12 - HTTPS proxy loop | Added opt-in trusted forwarded scheme handling for a private nginx upstream and documented API and admin settings. |
| H13 - Standalone FastAPI search | Retired the unauthenticated search endpoint and removed it from the deployment topology. |
| H14 - Lead assignment and conversion | Restricted executive assignments and required manager or admin authority and a qualified lead for the transition to Won across the reviewed write paths. |
| New npm advisories | Updated the lockfile to Vite 8.3.8, follow-redirects 1.16.3 and source-map-js 1.2.4. |

## Local verification

- **274 Django tests passed** in SQLite with a test-only fast password hasher.
  **23 security tests passed** separately with Django's normal password hasher.
  The bootstrap regression test returned 200 on the original revision and 404 after the fix.
- Migration consistency, fresh SQLite migrations, static collection and Django deployment security checks passed.
  An in-process production-settings smoke test covered forwarded HTTPS, disabled routes and private media.
- The frontend production build passed and excluded all three demo HTML files.
  Registry-backed npm and Python advisory scans reported zero known vulnerabilities in the tested dependency sets.
- Frontend lint exited successfully with 250 warnings, the same count as the baseline.
  The bundle-size and OpenAPI schema warnings remain.

## Test deployment configuration

Use Python 3.14, Gunicorn under systemd, private PostgreSQL, and nginx with Certbot.
Build React off-host with Node 24 LTS and `npm ci`.
Publish only `frontend/dist/` and Django's collected static assets.
Proxy `/api/` and `/admin/` with a trusted scheme header and keep recordings outside the nginx document root.
Chat uses HTTP polling.
Start with one Gunicorn worker and two threads, a small PostgreSQL memory budget, and 1-2 GiB of swap for short peaks.
Use off-host backups and schedule JWT and Django session cleanup.
Docker, Redis, FastAPI, and a Node process are unnecessary for the core runtime.

| Scope | Environment variable names |
| --- | --- |
| Core | `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `TRUST_HTTPS_PROXY`, `CSRF_TRUSTED_ORIGINS` |
| CORS and JWT tuning | `CORS_ALLOWED_ORIGINS`, `JWT_ACCESS_LIFETIME_MINUTES`, `JWT_REFRESH_LIFETIME_DAYS` |
| PostgreSQL | `DATABASE_URL`, or `DB_ENGINE`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` |
| Optional capabilities | `ENABLE_PUBLIC_LEAD_INTAKE`, `ENABLE_CALL_AUDIO`, `ENABLE_AI`, `ENABLE_TELEGRAM`, `MEDIA_ROOT` |
| Resend | `RESEND_API_KEY`, `RESEND_FROM_EMAIL`, `DEFAULT_FROM_EMAIL`, `EMAIL_TIMEOUT` |
| SMTP alternative | `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `EMAIL_USE_SSL`, `EMAIL_TIMEOUT`, `DEFAULT_FROM_EMAIL` |
| Gemini | `AI_PROVIDER`, `GEMINI_API_KEY` or `GOOGLE_API_KEY`, `GEMINI_MODEL` |
| Telegram | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_BOT_USERNAME`, `TELEGRAM_WEBHOOK_SECRET` |
| Separate frontend API origin | `VITE_API_URL` |
| Non-interactive admin provisioning | `DJANGO_SUPERUSER_EMAIL`, `DJANGO_SUPERUSER_FIRST_NAME`, `DJANGO_SUPERUSER_LAST_NAME`, `DJANGO_SUPERUSER_PASSWORD` |
