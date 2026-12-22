# Security policy

## Required controls

- Passwords use Django's configured password hashers. Tokens and secrets never appear in logs or source.
- New accounts cannot authenticate or join an organization until a time-limited email verification token is redeemed. Verification tokens are placed in the URL fragment, so the browser does not send them in the HTTP request URL.
- Password reset is rate-limited and returns the same response for known and unknown emails. Successful reset invalidates outstanding refresh tokens; existing access tokens remain valid only until their short expiry.
- Backend authentication, role checks, and tenant-scoped querysets protect every private resource.
- Browser access and rotating refresh JWTs use HttpOnly, SameSite=Lax cookies; browser state-changing requests require a CSRF token. The web app keeps no JWT in JavaScript storage. The desktop client uses separate bearer-token endpoints and stores tokens in memory.
- Production requires HTTPS, explicit allowed hosts, restrictive CORS, secure cookies, and managed secrets.
- The production web proxy sends a restrictive Content Security Policy, nosniff, frame denial, and same-origin referrer policy. Keep the policy aligned with any future external assets or APIs.
- Validate input and use ORM queries. Apply rate limits to login and sensitive mutations before public exposure.
- Record security-relevant administrative and approval actions in append-only audit history.
- Separate buyer/employee-facing personal data from manager/HR access through explicit policies.

## Monitoring privacy

Monitoring must be visible and governed by an organisation policy and employee notice. Do not collect keystroke contents, clipboard data, passwords, private messages, page contents, covert screenshots, or hidden recordings. Record only approved application metadata and session events. Show permission failures and allow employees to view their own records. Activity is not proof of performance or absence and cannot by itself trigger discipline.

The desktop client requires employee opt-in and an active work session before sampling executable/bundle identifiers and idle duration once per minute. The encrypted local queue uses an OS credential-store key. If the store is unavailable or the key is missing, queue access fails closed. Ingestion is limited to the authenticated employee's device and work session, rejects unknown metadata, and deduplicates event IDs. Client registration cannot undo device revocation.

## Tenant isolation

Tenant IDs supplied by clients are data selectors only, never authority. Every query and mutation verifies the authenticated user's active organization membership and role. Cross-tenant denial tests are release gates.

## Operations

Use encrypted backups and test restore before production. Scan dependencies and review migration plans. Production deploys and destructive schema operations require explicit approval. Privacy notices, retention/deletion periods, and Indian legal obligations must be reviewed by the organisation before launch.

## Incident handling

Production release must define owner, escalation contacts, credential rotation, audit retention, backup recovery, and user notification procedures. These are not configured yet.
