# System architecture

## Goals and boundaries

Use a modular monolith for the first release. Keep tenant boundaries explicit in models, services, and API querysets. Split background workers, WebSocket delivery, and the desktop agent only where the product needs separate runtime behavior.

## Components

```text
Browser
   | HTTPS / JSON REST and authenticated WebSocket
   v
Host TLS reverse proxy -> Nginx/React container -> Django/Daphne API container
                                      |              (modular monolith)
                                      +---- static    +---- PostgreSQL
                                                     +---- Redis Channels layer
                                                     +---- notification outbox worker

Visible employee desktop agent
       | authenticated, idempotent activity batches
       +---- Django REST API
```

The portable Compose deployment uses persistent PostgreSQL/Redis volumes and a one-shot migration/static collection service before the API and notification worker start. Task changes and durable notification delivery intents commit in one database transaction; the worker dispatches outbox records to authenticated Redis Channels groups and retries failures. It serves the React manager/employee workspace and proxies REST and WebSocket requests to the backend container.

## Backend boundaries

- `accounts`: custom user identity, authentication, and login lifecycle.
- `organizations`: tenant records and role-bearing memberships.
- `people`: employees, departments, teams, and reporting relationships.
- `tasks`: assignment, state transitions, evidence, and approval history.
- `attendance`, `monitoring`, `devices`: separate records and policies; monitoring is never treated as attendance approval.
- `work_sessions`: registered employee devices, explicit sessions, and idempotent app/idle metadata events.
- `analytics`: scoped summaries computed from task, session, and activity records.
- `notifications`: recipient-scoped persisted messages and transactional outbox records; a dedicated worker retries delivery to authenticated Channels groups.
- `audit`: immutable security and business events (planned).

Business transitions belong in services, serializer validation handles request shape, and permissions/querysets enforce access. Each organization-owned record must have an explicit organization foreign key or a traceable parent relationship.

## Phase 1 data flow

An authenticated user creates an organization. One database transaction creates the organization and its initial `COMPANY_ADMIN` membership. Listing organizations returns only memberships for the requesting user. Client-supplied tenant identifiers cannot expand the queryset.

## Data and runtime choices

- PostgreSQL is the production and CI database; UUID primary keys and timezone-aware timestamps are standard.
- Local tests may use isolated SQLite if no PostgreSQL service is available, with PostgreSQL CI as the integration gate.
- Browser JWTs are issued in HttpOnly, SameSite=Lax cookies; unsafe requests use Django CSRF validation and browser refresh rotates/blacklists refresh tokens. The desktop client uses separate bearer-token routes. The browser WebSocket handshake sends its access cookie; clients cannot read either browser JWT.
- Secrets are provided through environment variables. Production uses HTTPS, secure cookies where applicable, restricted CORS, and explicit allowed hosts.
- Django runs under Daphne/ASGI for WebSocket support. `REDIS_URL` configures the production/CI Channels layer; local debug mode uses the in-memory layer.

## Security boundaries

Authenticate before exposing tenant APIs. Check membership on every tenant read and write. Validate role and object scope on the backend. WebSocket groups must be tenant/team scoped. Desktop events must be tied to authenticated devices, employees, and sessions. Monitoring is visible, opt-in, policy-governed metadata collection only.

## Scaling path

Start with indexed relational queries and pagination. Event uploads are batched in groups of up to 100. Channels and the notification outbox worker use Redis and PostgreSQL in CI and production. Partition activity events only after volume measurements justify it.

## Deployment shape

GitHub Actions runs tests and builds portable deployment images without publishing or deploying them. The Compose stack is ready for a selected host behind a trusted TLS proxy. No cloud account, host, production secret, or deployment target is selected yet.
