# Deployment guide

## Vercel multi-service project

The repository-root `vercel.json` declares a Django `backend` service and Vite `frontend` service. It routes `/api/*` and `/ws/*` to Django, then routes other paths to the SPA. These prefixes match the frontend client's same-origin `/api/v1` and `/ws` requests, so the browser keeps the HttpOnly cookie and CSRF flow on the Vercel deployment origin. The Django project exposes ASGI for authenticated WebSockets.

The Vercel project `innovative-worksphere` is connected to this repository and `main`. The public project domain serves the SPA, and `/api/v1/health/` returned `{"status":"ok"}` on 2026-12-26. The health endpoint confirms that the request function can reach the database; it does not certify the other runtime services below. Set the Vercel project root to the repository root so Vercel reads the top-level Services config. Keep `SECRET_KEY`, `DEBUG=False`, explicit `ALLOWED_HOSTS`, `DATABASE_URL`, `REDIS_URL`, `DOCUMENT_ENCRYPTION_KEYS`, `FRONTEND_BASE_URL`, SMTP settings, Google Calendar OAuth settings, and `CSRF_TRUSTED_ORIGINS` in server-side environment configuration. For Neon, use its pooled PostgreSQL connection string for app requests and keep its `sslmode` setting; Django defaults to TLS-required if `sslmode` is omitted. Keep `DB_CONN_MAX_AGE=0` for serverless requests. Run migrations with the direct (non-pooled) Neon connection URL. Do not expose backend secrets as `VITE_*` variables. Keep `VITE_API_BASE_URL` unset so browser requests use the same-origin routed paths.

Run Django migrations once against the managed PostgreSQL database before accepting traffic. Do not run migrations as part of each Vercel function invocation. Verify `/api/v1/health/`, sign-in, a CSRF-protected action, and a WebSocket notification after deployment.

The two request services do not call each other server-side: the browser calls public `/api` and `/ws` routes, so no service binding is needed. PostgreSQL and Redis are external managed dependencies, not Vercel services. The Vercel project has a sensitive production `CRON_SECRET`; its Hobby-compatible root schedule calls `/api/v1/internal/scheduled-work/` daily at 03:00 UTC with its bearer secret. That job runs due task-deadline rules, helpdesk SLA reminders, helpdesk attachment retention, notification outbox delivery, and queued automation emails. Audit and employee-document retention remain in Compose workers while private files use local filesystem storage. More frequent runs require a Vercel plan that supports them or an external scheduler.

The current Vercel environment has `ALLOW_IN_MEMORY_CHANNEL_LAYER=true`; this allows startup but does not provide cross-instance or durable WebSocket delivery. Its `EMAIL_BACKEND` is Django console, so invite and password-reset messages are not delivered externally. Private employee document encryption uses filesystem storage, which is not durable across Vercel serverless instances. Configure managed Redis, SMTP, and durable encrypted object storage before relying on these features in production. The existing Compose stack remains the complete supported runtime for persistent and background workloads.

For Gmail/Google Workspace SMTP, set `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, `EMAIL_HOST=smtp.gmail.com`, `EMAIL_PORT=587`, `EMAIL_USE_TLS=True`, `EMAIL_HOST_USER` to the sender account, `EMAIL_HOST_PASSWORD` to that account's App Password, and `DEFAULT_FROM_EMAIL` to the sender address. Store the App Password as a sensitive Vercel environment variable; do not add it to the repository or paste it into chat.

For Google Calendar sync, enable the Google Calendar API and register this exact authorized redirect URI in the Google OAuth Web client: `https://innovative-worksphere.vercel.app/api/v1/calendar/google/callback/`. Set `GOOGLE_CALENDAR_CLIENT_ID` and sensitive `GOOGLE_CALENDAR_CLIENT_SECRET` in Vercel production. WorkSphere requests offline `calendar.events` access, encrypts refresh tokens with the managed `DOCUMENT_ENCRYPTION_KEYS`, and syncs each user's visible WorkSphere events into their Google primary calendar when they choose **Sync now**. Google events are not imported. The private ICS subscription remains available for read-only subscriptions in Google Calendar and other calendar clients.

## Container stack

`compose.yaml` builds and runs the React/Nginx web client, Django/Daphne API, notification outbox worker, deadline automation scheduler, helpdesk SLA reminder worker, document-retention worker, audit-retention worker, PostgreSQL, and Redis. It runs migrations and Django `collectstatic` once before starting the API and workers. The web container serves the React build and proxies REST, Django static files, and authenticated WebSockets to the API. PostgreSQL and Redis are private to the Compose network and use persistent volumes.

The API image runs as a non-root user. Container health checks wait for the database, Redis, and API readiness before exposing the web service. The root project `.dockerignore` excludes local databases, credentials, caches, and frontend dependencies from build contexts.

## Required deployment configuration

1. Use a host with Docker Engine and Docker Compose V2.
2. Copy `deploy/env.example` to the ignored root `.env` file. Set a unique `SECRET_KEY`, a strong `POSTGRES_PASSWORD`, the deployed hostname in `ALLOWED_HOSTS` and `FRONTEND_BASE_URL`, working SMTP credentials, and `DOCUMENT_ENCRYPTION_KEYS` with a Fernet key from the deployment secret manager. Keep `.env` out of source control and restrict it to the deployment operator. Add `CSRF_TRUSTED_ORIGINS` only when the browser frontend is hosted on a different origin; use full scheme-and-host origins.
3. Keep `TRUST_PROXY_SSL=True` only when a trusted TLS reverse proxy terminates HTTPS and forwards `X-Forwarded-Proto: https`. Production defaults to `SECURE_SSL_REDIRECT=True` and refuses that setting without the trusted-proxy declaration. By default, the web container binds to `127.0.0.1:8080`; configure the host proxy to send HTTPS traffic there. A platform load balancer on another host needs a private network route and an appropriate `PUBLIC_BIND_ADDRESS`.
4. Validate and deploy:

```sh
docker compose config --quiet
docker compose up --build -d
docker compose ps
docker compose logs migrate backend notification-worker web
```

## Operational follow-up

- Set each tenant's audit and employee-document retention periods in the relevant admin screens. Preview document deletion with `docker compose exec backend python manage.py prune_employee_documents`; apply only after reviewing the count with `--execute`.
- Before turning on encrypted document storage for existing installations, configure `DOCUMENT_ENCRYPTION_KEYS` in the secret manager and run `docker compose exec backend python manage.py encrypt_employee_documents`. Retain old Fernet keys in the comma-separated key ring during key rotation.
- Capture representative PostgreSQL plans after deployment with `docker compose exec backend python manage.py capture_query_plans <organization-uuid>`. Save the output with the tenant size and database version, then compare plans before and after any index change.
- The helpdesk reminder and document retention workers poll automatically. External calendar-provider sync still needs the public HTTPS deployment and provider credentials; local recurrence is available without that integration.

The first migration service runs `migrate` and `collectstatic`; the backend and notification worker start only when that service, PostgreSQL, and Redis are healthy. Task updates and notification rows plus their outbox delivery intent commit together. The worker polls the durable database outbox and delivers events to Redis Channels with exponential retry and lease recovery. The public health endpoint is `GET /api/v1/health/`; it confirms database access and returns only `{"status":"ok"}`.

The audit-retention and employee-document workers check configured organization policies daily. No audit or employee-document data is pruned until a Company Admin or HR Admin configures a retention period. Employee PDF files are encrypted before storage. For an existing deployment, set the managed key and run `docker compose run --rm backend python manage.py encrypt_employee_documents` before serving existing documents through the updated API. For key rotation, provide the new primary Fernet key followed by previous keys, run the command, then remove retired keys after re-encryption. Retain encrypted document backups and all required keys together. The document-retention command is dry-run by default; the Compose worker runs with `--execute` after an explicit per-organization policy is configured.

GitHub CI now takes a custom-format PostgreSQL dump after migrations, restores it into a fresh isolated database, and compares migration-record counts. This checks archive readability and schema restoration; production backup encryption, retention, off-host storage, and restore drills still need environment-specific setup.

## Secrets and data

`deploy/env.example` contains empty secret values so Compose rejects an unconfigured deployment. Generate a new Django key for each environment, for example with `python -c 'import secrets; print(secrets.token_urlsafe(64))'`. Do not reuse the local manager credentials or CI placeholders.

`SECURE_HSTS_SECONDS` stays at `0` until the selected hostname and every relevant access path have verified HTTPS. Then set an HSTS duration (for example `31536000`) after confirming subdomain coverage; keep subdomains and preload disabled unless the whole domain is ready for those browser policies. CI disables the redirect because its test client uses plain HTTP; the example deployment enables it behind the trusted TLS proxy.

PostgreSQL, Redis, and Django static files use named volumes. Back up PostgreSQL and test restoring it before upgrades. `docker compose down -v` deletes persistent volumes and must not be used for routine upgrades.

## Current deployment boundary

The repository builds deployment images and checks the Compose stack in GitHub Actions. Vercel automatically deploys the connected `main` branch to `innovative-worksphere.vercel.app`; the latest deployment on 2026-12-26 was READY. Neon is connected to the Vercel backend, and the public API health check succeeded. This confirms the frontend and request-time API/database path only. Vercel does not start the Compose worker containers, and the observed production config still uses console email, in-memory Channels, and local filesystem document storage.

Before production use, configure and verify managed Redis, a real SMTP sender, durable encrypted document storage, scheduled/always-on workers, encrypted off-host PostgreSQL backups with restore drills, production alerts/observability, and representative load testing. The Vercel project also has SSO deployment protection enabled for non-custom domains; use the configured project/domain access policy when sharing the site publicly.
