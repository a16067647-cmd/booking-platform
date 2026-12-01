# Booking Platform

Telegram Mini App + aiogram bot + FastAPI + PostgreSQL appointment booking project.

## Project status

This is an improved MVP implementation, not a certified production service. Core authentication, customer booking, specialist ownership checks, booking conflict handling, public specialist applications with admin approval, service creation API, schedule update API, gallery upload validation, booking cancellation/status transitions, and reminder jobs are implemented. Before public launch, deploy to a staging environment, apply the database migration, run the test suite against PostgreSQL, and complete the live Telegram flow.

## Security first

- The supplied ZIP does not contain a `.env` file. Keep it that way: never put real credentials in ZIP archives, source control, or public hosting logs. If you previously shared real credentials elsewhere, rotate them.
- Copy `.env.example` to `.env` for local development, or set environment variables in your hosting provider. Never commit `.env`.
- Production requires a strong `JWT_SECRET`, `BOT_TOKEN`, and `WEBHOOK_SECRET` (32+ characters for webhook secret). Set `SUPER_ADMIN_IDS` to a comma-separated list of trusted Telegram numeric user IDs; without it, no account can moderate applications.
- Telegram Mini App API calls must use `Authorization: Bearer <session-token>` after `/api/auth/telegram`.
- Private specialist routes require a specialist session tied to that specialist ID.

## Local setup

1. Use Python 3.12 and install `requirements.txt` (install `requirements-dev.txt` for tests and dependency auditing).
2. Configure `.env` using `.env.example`; set `APP_ENV=development` for local work. For production, replace every placeholder and provide a 64-character hex backup key.
3. Provision PostgreSQL and set `DATABASE_URL` to a SQLAlchemy async URL, e.g. `postgresql+asyncpg://...`.
4. Take a backup, review duplicate customers and active booking overlaps, then run `alembic upgrade head`. Existing specialists are grandfathered as approved; new specialist applications are pending by default. Trial-only accounts are converted to active without expiry because payments are deferred. The migration creates missing tables and applies integrity constraints; it will stop if existing data violates them.
5. Start the app with `uvicorn api.main:app --host 0.0.0.0 --port 8000`.

## Deployment notes

- Use HTTPS and set `BASE_URL` to the exact public origin, without a trailing slash.
- Configure the Telegram webhook using `WEBHOOK_PATH` and `WEBHOOK_SECRET`.
- Run **one API worker** while the in-process APScheduler is enabled. For multiple API workers, move scheduled jobs to a dedicated single worker or external scheduler.
- The local gallery upload directory is persistent only if your hosting volume is persistent. For ephemeral hosting, configure object storage and adapt the upload backend before relying on gallery persistence.
- Encrypted local PostgreSQL backup/restore scripts are included; managed backups and a verified restore procedure are still strongly recommended.
- Set proxy/CDN rate limits for authentication, slots, booking, and uploads; in-process limits are not a substitute for shared rate limiting.

## Core API

- `POST /api/auth/telegram` — verify Telegram Mini App initData and issue a short-lived session token.
- `GET /api/admin/specialists?status=pending` — list specialist applications (super-admin only).
- `PATCH /api/admin/specialists/{specialist_id}/approval?status=approved|rejected` — moderate an application (super-admin only).
- `GET /api/specialist/{deep_link_token}` — public specialist profile and active services.
- `GET /api/slots/{specialist_id}?date=YYYY-MM-DD&duration=30` — public availability.
- `POST /api/book` — authenticated booking.
- `GET /api/my-bookings` — authenticated customer's bookings.
- `POST /api/my-bookings/{booking_id}/cancel` — cancel own future booking.
- `GET /api/specialist/dashboard/{specialist_id}` — specialist-owned dashboard.
- Telegram admin commands: `/pending`, `/approve SPECIALIST_ID`, `/reject SPECIALIST_ID`, `/adminpanel`.
- `POST /api/specialist/{specialist_id}/services` — add service.
- `PUT /api/specialist/{specialist_id}/schedule` — update working schedule.
- `POST /api/specialist/{specialist_id}/bookings/{booking_id}/status?status=accepted|declined|completed|cancelled` — specialist booking state transition.

## Checks

Run `python -m pytest -q`, `python -m compileall -q api bot core db scripts tests alembic`, `node --check webapp/app.js`, and `pip-audit`. A PostgreSQL staging database is required to verify transactions, locking, constraints, and migration behavior.
