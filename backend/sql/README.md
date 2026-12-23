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
