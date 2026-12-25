# Private employee documents — Phase 13 slice

## Access boundary

- An employee can list, upload, download and delete only documents linked to their active employee profile.
- Company Admin and HR Admin can list, upload for, download and delete documents across the organization.
- Managers and Team Leads cannot list, upload or download private employee documents. Foreign IDs return not found on object routes.
- Employee uploads derive the target profile from the authenticated user. Admin/HR uploads must name an active employee in the same organization.

## File handling

- Accept only PDF files up to 10 MiB; check the `.pdf` extension and `%PDF-` signature server-side.
- Generate a random server filename under `PRIVATE_DOCUMENT_ROOT`; never use the client filename as a storage path.
- Do not expose the storage directory through Django static/media URLs or Nginx. Downloads stream through an authenticated API with attachment disposition, `nosniff` and `private, no-store`.
- Audit records store document/employee IDs only. PDF bytes, document titles and original filenames are not copied to audit metadata.
- Local filesystem storage and the Compose named volume are not encrypted by the application. Any later deployment must provide encrypted persistent storage and protected backups.

## Retention

Employees and Company/HR Admins can delete documents through the API. An automatic retention period and legal-hold policy have not been supplied, so scheduled deletion is not configured; define the record policy before production use.
