# Current Status

## MVP code review and repair

Latest changes in this working copy:
- Fixed missing SQLAlchemy `or_` import in public specialist lookup and slot queries.
- Added specialist moderation state (`pending`, `approved`, `rejected`) with database constraint and migration.
- Changed specialist onboarding to public applications without invitation keys.
- Restricted public profile lookup, slots, bookings, public gallery and walk-in records to approved specialists.
- Added super-admin moderation API and Telegram `/pending`, `/approve`, `/reject` commands with audit logging and applicant notification.
- Existing specialists are migrated as approved to avoid unexpectedly hiding current businesses.


This repository has been repaired for the core MVP flow. The earlier claim that the project was 99% ready was inaccurate and has been removed.

Implemented in this revision:
- Fixed application router registration and development imports without a real bot token.
- Required verified Telegram Mini App authentication for booking and customer history.
- Added signed, short-lived bearer sessions and specialist ownership checks.
- Added schedule/service/booking validation and per-specialist row locking.
- Added PostgreSQL exclusion constraint setup for active booking overlap prevention.
- Fixed customer uniqueness, Telegram ID column size and service/booking constraints.
- Fixed specialist onboarding custom profession handling.
- Added specialist service/schedule APIs and Mini App controls.
- Added customer cancellation, specialist booking transitions and visit records.
- Added reminder deduplication and encrypted PostgreSQL backup scripts.
- Added upload decoding/re-encoding, image size limits and deployment protections.

## Verification limitation

Python source compilation, browser JavaScript syntax checks, and the local pytest suite passed in the review container after the latest moderation changes. AES-GCM backup encryption/decryption round-trip passed. FastAPI startup, PostgreSQL transaction/concurrency tests, Docker build and Telegram end-to-end tests could not be run because this environment is missing runtime packages (`aiogram`, `asyncpg`) and has no live database/bot credentials. The local unit suite currently passes 13 tests.

Do not call this production-certified. Follow README.md, SECURITY.md and migrations/README.md before deployment.
