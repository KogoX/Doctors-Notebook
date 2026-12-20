# Database migrations

Run each migration once against the Oracle schema used by the API, in numeric
filename order, before deploying backend code that depends on its new columns.

For this profile/settings update, run `001_doctor_profile.sql` as the owner of
the `DOCTORS` table. It adds doctor specialty and photo fields and an active
flag. Account removal deactivates and anonymizes the doctor row rather than
deleting it, so existing patient and visit records remain in the database.
