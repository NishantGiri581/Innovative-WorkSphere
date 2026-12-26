# Innovative WorkSphere

Browser-based employee management and task workflow system with manager and employee dashboards, Django REST/ASGI APIs, React web client, PostgreSQL, and Redis.

## Current status

Managers assign employees tasks with priority and due dates, track status and completion evidence, and receive progress notifications. Employees have a personal task dashboard and submit work for manager review. Both roles use the browser. Deployment images and a PostgreSQL/Redis Compose stack are available; choose the hosting environment and provide its secrets before deployment. See [AI.md](AI.md) and [docs/IMPLEMENTATION_ROADMAP.md](docs/IMPLEMENTATION_ROADMAP.md) for current status.

## Deployment

The deployment package is the intended application runtime. Follow [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md) to configure the ignored `.env` file, trusted HTTPS proxy, and run the Docker Compose V2 stack. It builds React/Nginx, non-root Django/Daphne, and background notification-worker images, starts PostgreSQL and Redis with health checks, and applies migrations before the API and worker start. GitHub Actions is configured to validate Compose and build these images without publishing or deploying them.

The repository root `vercel.json` configures Vercel Services for the Vite frontend and Django API under one project. It routes `/api/*` and `/ws/*` to Django and all other paths to the frontend. The connected Vercel project deploys `main`; the production frontend and `/api/v1/health/` were reachable on 2026-12-26. Before treating the hosted app as production-ready, review the remaining managed Redis, SMTP, durable document storage, worker/scheduler, backup, and monitoring requirements in the deployment guide.

## Developer checks

These commands verify source changes; Docker Compose is the intended application runtime. Backend tests can use SQLite, while GitHub CI covers PostgreSQL and Redis. A separate notification worker drains the durable PostgreSQL outbox and retries WebSocket delivery through Redis.

For a one-shot local task deadline reminder scan, run `cd backend && python manage.py run_task_deadline_automation`. The configured Compose runtime polls deadline rules every 60 seconds.

Browser sign-in uses HttpOnly SameSite=Lax access and refresh cookies with CSRF protection; cookies are Secure when Django runs outside debug mode.

```sh
cd backend
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test
```

```sh
cd frontend
npm ci
npm test
npm run build
```

## Project documentation

- [Repository audit](docs/PROJECT_AUDIT.md)
- [Current state audit](docs/CURRENT_STATE_AUDIT.md)
- [Feature inventory](docs/FEATURE_INVENTORY.md)
- [Security audit](docs/SECURITY_AUDIT.md)
- [Role permission matrix](docs/ROLE_PERMISSION_MATRIX.md)
- [Test reconciliation](docs/TEST_RECONCILIATION.md)
- [System architecture](docs/SYSTEM_ARCHITECTURE.md)
- [Database design](docs/DATABASE_DESIGN.md)
- [API specification](docs/API_SPECIFICATION.md)
- [Security policy](docs/SECURITY_POLICY.md)
- [Testing strategy](docs/TESTING_STRATEGY.md)
- [Implementation roadmap](docs/IMPLEMENTATION_ROADMAP.md)
- [Deployment guide](docs/DEPLOYMENT_GUIDE.md)
