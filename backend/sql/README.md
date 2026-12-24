# Database migrations

Run each migration once against the Oracle schema used by the API, in numeric
filename order, before deploying backend code that depends on its new columns.

Run `001_doctor_profile.sql` and then `002_email_authentication.sql` as the
owner of the `DOCTORS` table before deploying the matching API.

The profile migration adds doctor specialty and photo fields and an active
flag. Account removal deactivates and anonymizes the doctor row rather than
deleting it, so existing patient and visit records remain in the database.
Email authentication adds verification and password-reset code hashes and
expiration timestamps and attempt counters. Email verification is optional:
unverified existing and new accounts can sign in and use the app. Verification
is available in account settings and requires configured SMTP delivery.

Run `003_offline_sync.sql` after migrations `001` and `002`, and before
deploying the sync API. It adds stable client UUIDs, update/deletion timestamps,
timestamp triggers, and the per-doctor idempotency table used by offline sync.
The repository does not include the original `PATIENTS` and `VISITS` table DDL;
before applying this migration, confirm those tables contain the referenced
columns (`patient_id`, `doctor_id`, `full_name`, `age`, `created_at`,
`visit_id`, `patient_id`, `diagnosis`, `plan`, and `visit_date`) and that
`created_at` and `visit_date` can be cast to `TIMESTAMP`. Back up the schema
before migration, particularly in production.
