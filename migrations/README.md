# Database migrations

The project now includes an Alembic async configuration and an initial secure-MVP revision. Configure `DATABASE_URL`, take a database backup, inspect existing duplicate customers and active booking overlaps, then run `alembic upgrade head`.

The revision creates missing tables without dropping existing data, upgrades Telegram IDs to `BIGINT`, adds customer/service/booking constraints, and installs the PostgreSQL active-booking exclusion constraint using `btree_gist`. Existing duplicate customer pairs or overlapping pending/accepted appointments must be resolved before the migration can complete.

The specialist approval column is also added idempotently: existing specialists are marked `approved`, while future applications default to `pending`. Super-admins can review applications with `/pending`, `/approve SPECIALIST_ID`, `/reject SPECIALIST_ID`, or the protected `/api/admin/specialists` endpoints.

The manual SQL files `20261201_security_booking_integrity.sql` and `20261201_specialist_approval.sql` are retained for operators who prefer manual migration, but do not apply the Alembic and manual migration paths to the same database.

A destructive downgrade is intentionally disabled. Restore a verified backup instead of attempting to reverse production schema changes.
