# Deployment guide

## Container stack

`compose.yaml` builds and runs the React/Nginx web client, Django/Daphne API, a notification outbox worker, PostgreSQL, and Redis. It runs migrations and Django `collectstatic` once before starting the API and worker. The web container serves the React build and proxies REST, Django static files, and authenticated WebSockets to the API. PostgreSQL and Redis are private to the Compose network and use persistent volumes.

The API image runs as a non-root user. Container health checks wait for the database, Redis, and API readiness before exposing the web service. The root project `.dockerignore` excludes local databases, credentials, caches, and frontend dependencies from build contexts.

## Required deployment configuration

1. Use a host with Docker Engine and Docker Compose V2.
2. Copy `deploy/env.example` to the ignored root `.env` file. Set a unique `SECRET_KEY`, a strong `POSTGRES_PASSWORD`, the deployed hostname in `ALLOWED_HOSTS` and `FRONTEND_BASE_URL`, and working SMTP credentials. Keep `.env` out of source control and restrict it to the deployment operator. Add `CSRF_TRUSTED_ORIGINS` only when the browser frontend is hosted on a different origin; use full scheme-and-host origins.
3. Keep `TRUST_PROXY_SSL=True` only when a trusted TLS reverse proxy terminates HTTPS and forwards `X-Forwarded-Proto: https`. Production defaults to `SECURE_SSL_REDIRECT=True` and refuses that setting without the trusted-proxy declaration. By default, the web container binds to `127.0.0.1:8080`; configure the host proxy to send HTTPS traffic there. A platform load balancer on another host needs a private network route and an appropriate `PUBLIC_BIND_ADDRESS`.
4. Validate and deploy:

```sh
docker compose config --quiet
docker compose up --build -d
docker compose ps
docker compose logs migrate backend notification-worker web
```

The first migration service runs `migrate` and `collectstatic`; the backend and notification worker start only when that service, PostgreSQL, and Redis are healthy. Task updates and notification rows plus their outbox delivery intent commit together. The worker polls the durable database outbox and delivers events to Redis Channels with exponential retry and lease recovery. The public health endpoint is `GET /api/v1/health/`; it confirms database access and returns only `{"status":"ok"}`.

GitHub CI now takes a custom-format PostgreSQL dump after migrations, restores it into a fresh isolated database, and compares migration-record counts. This checks archive readability and schema restoration; production backup encryption, retention, off-host storage, and restore drills still need environment-specific setup.

## Secrets and data

`deploy/env.example` contains empty secret values so Compose rejects an unconfigured deployment. Generate a new Django key for each environment, for example with `python -c 'import secrets; print(secrets.token_urlsafe(64))'`. Do not reuse the local manager credentials or CI placeholders.

`SECURE_HSTS_SECONDS` stays at `0` until the selected hostname and every relevant access path have verified HTTPS. Then set an HSTS duration (for example `31536000`) after confirming subdomain coverage; keep subdomains and preload disabled unless the whole domain is ready for those browser policies. CI disables the redirect because its test client uses plain HTTP; the example deployment enables it behind the trusted TLS proxy.

PostgreSQL, Redis, and Django static files use named volumes. Back up PostgreSQL and test restoring it before upgrades. `docker compose down -v` deletes persistent volumes and must not be used for routine upgrades.

## Current deployment boundary

The repository now builds deployment images in GitHub Actions and includes portable Compose configuration. The workflow does not push images or deploy a release. No production host, domain, TLS proxy, managed PostgreSQL/Redis service, SMTP account, or deployment secrets have been selected. Production deployment needs those environment-specific values and a deliberate release step.

Production backup encryption/retention and off-host restore drills, load testing, and production observability remain future work.
