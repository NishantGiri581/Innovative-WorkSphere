# System architecture

## Goals and boundaries

Use a modular monolith for the first release. Keep tenant boundaries explicit in models, services, and API querysets. The browser is the only employee and manager client; the background notification worker and WebSocket delivery run as supporting services.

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
```

The portable Compose deployment uses persistent PostgreSQL/Redis volumes and a one-shot migration/static collection service before the API and notification worker start. Task changes and durable notification delivery intents commit in one database transaction; the worker dispatches outbox records to authenticated Redis Channels groups and retries failures. It serves the React manager/employee workspace and proxies REST and WebSocket requests to the backend container.

## Backend boundaries

- `accounts`: custom user identity, authentication, and login lifecycle.
- `organizations`: tenant records and role-bearing memberships.
- `people`: employees, departments, teams, and reporting relationships.
- `projects`: team-owned project records and team-scoped lifecycle access.
- `tasks`: assignment, state transitions, evidence, and approval history.
- `attendance`: employee-initiated manual clock-in/out records with tenant/team-scoped reads; no desktop or device data.
- `helpdesk`: text-only tickets and replies with requester, managed-team and organization-scoped access.
- `team_calendar`: team-owned events with employee member-team reads and manager-scoped writes.
- `announcements`: organization-wide text notices; active members read, management roles publish.
- `assets`: team-owned equipment inventory with manager/admin assignment and employee-assignee reads.
- `employee_documents`: private PDFs stored outside public web roots; employee self-scope and Company/HR Admin organization scope, with authorized streaming downloads.
- `analytics`: scoped summaries computed from tasks.
- `notifications`: recipient-scoped persisted messages and transactional outbox records; a dedicated worker retries delivery to authenticated Channels groups.
- `audit`: tenant-scoped append-only business events for organization/membership, department/team, employee and task changes; a paginated admin/HR read API. Retention is not configured.
- `automation`: management-only, tenant-scoped task-event notification rules and execution history. Rules call the existing notification/outbox service; source-event idempotency is enforced in PostgreSQL. No arbitrary code or AI provider is executed.
- The Compose `automation-scheduler` runs `run_task_deadline_automation` every 60 seconds. A one-shot invocation is available for local checks; deadline checks use timezone-aware task deadlines and explicit rule cadence.

Business transitions belong in services, serializer validation handles request shape, and permissions/querysets enforce access. Each organization-owned record must have an explicit organization foreign key or a traceable parent relationship.

## Phase 1 data flow

An authenticated user creates an organization. One database transaction creates the organization and its initial `COMPANY_ADMIN` membership. Listing organizations returns only memberships for the requesting user. Client-supplied tenant identifiers cannot expand the queryset.

## Data and runtime choices

- PostgreSQL is the production and CI database; UUID primary keys and timezone-aware timestamps are standard.
- Local tests may use isolated SQLite if no PostgreSQL service is available, with PostgreSQL CI as the integration gate.
- Browser JWTs are issued in HttpOnly, SameSite=Lax cookies; unsafe requests use Django CSRF validation and browser refresh rotates/blacklists refresh tokens. REST Bearer authentication is disabled. The browser WebSocket handshake sends its access cookie; clients cannot read either browser JWT.
- Secrets are provided through environment variables. Production uses HTTPS, secure cookies where applicable, restricted CORS, and explicit allowed hosts.
- Django runs under Daphne/ASGI for WebSocket support. `REDIS_URL` configures the production/CI Channels layer; local debug mode uses the in-memory layer.

## Security boundaries

Authenticate before exposing tenant APIs. Check membership on every tenant read and write. Validate role and object scope on the backend. WebSocket groups are tenant/user scoped; the ASGI application validates allowed browser origins, cookie identity, and active organization membership. The product does not collect employee device activity data.

## Scaling path

Start with indexed relational queries and pagination. Channels and the notification outbox worker use Redis and PostgreSQL in CI and production.

## Deployment shape

GitHub Actions runs tests and builds portable deployment images without publishing or deploying them. The Compose stack is ready for a selected host behind a trusted TLS proxy. No cloud account, host, production secret, or deployment target is selected yet.
