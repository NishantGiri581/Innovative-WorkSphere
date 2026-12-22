# Innovative WorkSphere

Employee management and workforce productivity system with separate manager and employee dashboards, Django REST/ASGI APIs, React web client, PostgreSQL, Redis, and an optional visible PySide6 desktop client.

## Current status

Managers assign employees tasks with priority and due dates, track status and completion evidence, and receive progress notifications. Employees have a personal task dashboard and submit work for manager review. Deployment images and a PostgreSQL/Redis Compose stack are available; choose the hosting environment and provide its secrets before deployment. Native desktop collection verification remains pending. See [AI.md](AI.md) and [docs/IMPLEMENTATION_ROADMAP.md](docs/IMPLEMENTATION_ROADMAP.md) for current status.

## Deployment

The deployment package is the intended application runtime. Follow [docs/DEPLOYMENT_GUIDE.md](docs/DEPLOYMENT_GUIDE.md) to configure the ignored `.env` file, trusted HTTPS proxy, and run the Docker Compose V2 stack. It builds React/Nginx, non-root Django/Daphne, and background notification-worker images, starts PostgreSQL and Redis with health checks, and applies migrations before the API and worker start. GitHub Actions is configured to validate Compose and build these images without publishing or deploying them.

## Developer checks

These commands verify source changes; Docker Compose is the intended application runtime. Backend tests can use SQLite, while GitHub CI covers PostgreSQL and Redis. A separate notification worker drains the durable PostgreSQL outbox and retries WebSocket delivery through Redis.

Browser sign-in uses HttpOnly SameSite=Lax access and refresh cookies with CSRF protection; cookies are Secure when Django runs outside debug mode. Desktop bearer credentials use the dedicated `/auth/token/desktop/` and `/auth/token/refresh/desktop/` routes.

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

Desktop client tests use `QT_QPA_PLATFORM=offscreen python -m unittest discover -s desktop/tests -v`.

## Project documentation

- [Repository audit](docs/PROJECT_AUDIT.md)
- [System architecture](docs/SYSTEM_ARCHITECTURE.md)
- [Database design](docs/DATABASE_DESIGN.md)
- [API specification](docs/API_SPECIFICATION.md)
- [Security policy](docs/SECURITY_POLICY.md)
- [Testing strategy](docs/TESTING_STRATEGY.md)
- [Implementation roadmap](docs/IMPLEMENTATION_ROADMAP.md)
- [Deployment guide](docs/DEPLOYMENT_GUIDE.md)
