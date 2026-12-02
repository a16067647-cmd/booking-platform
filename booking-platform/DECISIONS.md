# Architecture and Implementation Decisions

1. **Backend:** FastAPI with SQLAlchemy 2.x async and PostgreSQL.
2. **Telegram:** aiogram 3.x webhook mode; Mini App uses Telegram WebApp `initData`.
3. **Authentication:** HMAC verification of Telegram initData, then a short-lived signed bearer token. API derives customer identity from the token; clients do not submit trusted Telegram IDs.
4. **Specialist ownership:** specialist session includes the specialist ID; private endpoints also verify the authenticated Telegram account owns that specialist.
5. **Booking integrity:** validate service ownership, active status, working schedule, booking horizon, future start and 15-minute grid. Serialize booking attempts with a specialist row lock and apply a PostgreSQL exclusion constraint for active overlaps.
6. **Schedule:** timezone is configured through `TIMEZONE` (default `Asia/Tashkent`). Booking timestamps are stored as naive local times; record timestamps such as `created_at` are UTC-naive. Convert explicitly when comparing them.
7. **Working days:** a weekday missing from the specialist's configured schedule is closed. No default hours are inferred for unselected days.
8. **Frontend:** vanilla HTML/CSS/JavaScript and Telegram WebApp SDK to keep the Mini App lightweight.
9. **Storage:** gallery currently uses local disk and must be backed by a persistent volume or object storage in production.
10. **Scheduler:** APScheduler runs in the API process. Deploy one API worker or move scheduled jobs to a dedicated worker to avoid duplicate jobs.
11. **Backups:** PostgreSQL custom-format dump encrypted with AES-256-GCM; requires external `pg_dump`/`pg_restore` binaries and a separate 32-byte key. Managed backups remain the primary recommended backup system.
12. **Specialist registration:** open applications; each new business is `pending` until a configured super-admin approves it. Existing specialists are grandfathered as approved during migration. Legacy invite-key schema is retained for backward compatibility but is no longer used by onboarding.
13. **Security:** `.env` is excluded from Git and Docker context; secrets are environment configuration only. The original uploaded `.env` was removed from the deliverable and its values must be rotated.
