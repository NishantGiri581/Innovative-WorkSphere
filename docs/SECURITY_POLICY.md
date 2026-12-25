# Security policy

## Required controls

- Passwords use Django's configured password hashers. Tokens and secrets never appear in logs or source.
- New accounts cannot authenticate or join an organization until a time-limited email verification token is redeemed. Verification tokens are placed in the URL fragment, so the browser does not send them in the HTTP request URL.
- Password reset is rate-limited and returns the same response for known and unknown emails. Successful reset invalidates outstanding refresh tokens; existing access tokens remain valid only until their short expiry.
- Backend authentication, role checks, and tenant-scoped querysets protect every private resource.
- Browser access and rotating refresh JWTs use HttpOnly, SameSite=Lax cookies; browser state-changing requests require a CSRF token. The web app keeps no JWT in JavaScript storage.
- Production requires HTTPS, explicit allowed hosts, restrictive CORS, secure cookies, and managed secrets.
- The production web proxy sends a restrictive Content Security Policy, nosniff, frame denial, and same-origin referrer policy. Keep the policy aligned with any future external assets or APIs.
- Validate input and use ORM queries. Apply rate limits to login and sensitive mutations before public exposure.
- Record security-relevant administrative and approval actions in append-only audit history.
- Separate buyer/employee-facing personal data from manager/HR access through explicit policies.

## Employee privacy

The product does not monitor employee devices or collect application usage, window titles, idle time, keystrokes, clipboard data, passwords, private messages, page contents, screenshots, or hidden recordings. Work progress is represented by assigned tasks, submitted evidence, and manager review.

Private employee PDFs are limited to the employee and Company/HR Admin roles. Files use generated storage names outside public web paths and are downloaded only through an authorized API. Automatic retention is not configured; define retention and encrypted storage/backup requirements before production.


## Tenant isolation

Tenant IDs supplied by clients are data selectors only, never authority. Every query and mutation verifies the authenticated user's active organization membership and role. Cross-tenant denial tests are release gates.

## Operations

Use encrypted backups and test restore before production. Scan dependencies and review migration plans. Production deploys and destructive schema operations require explicit approval. Privacy notices, retention/deletion periods, and Indian legal obligations must be reviewed by the organisation before launch.

## Incident handling

Production release must define owner, escalation contacts, credential rotation, organization audit-retention settings, backup recovery, and user notification procedures. The application exposes tenant-scoped retention configuration; each organization must set its own period before the daily worker prunes events.
