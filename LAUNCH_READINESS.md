# Launch Readiness — current working build

## Completed in this review pass

- Fixed the missing SQLAlchemy `or_` import in public specialist lookup and availability queries.
- Added `approval_status` (`pending`, `approved`, `rejected`) to specialist records with a database check constraint and index.
- New specialists can apply without invitation keys; they remain private until a super-admin approves them. Since payments are deferred, new registrations do not receive an expiring trial.
- Existing specialists are grandfathered as approved by the migration. Legacy `trial` accounts are made active without an expiry because paid subscriptions are not part of this launch.
- Public profile lookup, availability, booking creation, public gallery, walk-in visits and daily summaries are restricted to approved specialists.
- Added protected super-admin API endpoints, Telegram moderation commands (`/pending`, `/approve`, `/reject`) and a basic Mini App moderation screen (`/adminpanel`).
- Added audit logging and applicant notification for approval/rejection.
- Added cache invalidation when an application's status changes.
- Removed a duplicate availability request from the quick-book frontend action.

## Checks run in this container

- `python -m compileall -q api bot core db scripts tests alembic` — passed.
- `node --check webapp/app.js` — passed.
- `python -m pytest -q` — 13 passed.
- Locale JSON parsing — passed.

## Not verified; required before public launch

- The review container does not have `aiogram` or `asyncpg` installed, so full FastAPI startup and Telegram handler execution were not run here.
- No configured PostgreSQL staging database was available. Apply the Alembic migration to a backup/staging database and test both fresh install and upgrade of existing data.
- No real Telegram bot token, webhook, domain, or super-admin IDs were available for end-to-end testing.
- Docker image build and provider deployment were not run.
- Load testing and query profiling against realistic booking volumes have not been performed. Do not promise zero lag until this is measured.
- The Mini App still needs complete Uzbek/Russian/English localization; locale JSON files alone do not make the whole interface multilingual.
- Notification delivery is best-effort after booking commits. A durable retry/outbox worker is still needed for production-grade delivery guarantees.
- Gallery files use local storage. Configure a persistent volume or object storage before using ephemeral hosting.
- Configure shared rate limits at a proxy/CDN or Redis-backed layer. In-memory fallback is not sufficient across multiple workers.
- Run one API worker while the in-process scheduler is enabled, or move scheduled jobs to a dedicated worker.

## Required production environment

- `BOT_TOKEN`
- `BOT_USERNAME`
- `WEBHOOK_SECRET` (32+ random characters)
- `JWT_SECRET` (32+ random characters)
- `DATABASE_URL` (PostgreSQL async URL)
- `BASE_URL` (public HTTPS origin)
- `SUPER_ADMIN_IDS` (comma-separated trusted Telegram numeric IDs)
- `BACKUP_ENCRYPTION_KEY` (64 hex characters)

Do not put real secrets in the ZIP or source repository.
