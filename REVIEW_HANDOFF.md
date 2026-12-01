# Independent Code Review Handoff

This is the repaired Booking Platform MVP source, cleaned of the original `.env` file. The original uploaded archive included live-looking credentials; rotate every secret from it before using any build.

## Changes in this revision

- Fixed FastAPI specialist router registration and tokenless development import behavior.
- Added Telegram initData verification (HMAC, freshness, duplicate key rejection, user ID validation) and short-lived JWT sessions.
- Removed trust in client-supplied Telegram IDs for booking and booking history.
- Added specialist ownership enforcement to private specialist endpoints.
- Validated service ownership, schedule, future time, booking horizon, slot grid and overlap.
- Added specialist-row locking and PostgreSQL exclusion constraint setup.
- Fixed closed weekday fallback and custom profession onboarding.
- Added public specialist registration with admin approval, approval-aware public visibility, protected admin API, Telegram moderation commands and a basic Mini App admin dashboard.
- Added customer cancellation, specialist status transitions, visit records, service management and schedule editing.
- Added deduplicated appointment/revisit reminders and pending booking expiry.
- Added encrypted PostgreSQL backup/restore scripts and backup key validation.
- Added image upload validation/re-encoding, `.dockerignore`, hardened environment handling, migration setup and docs.

## Tests performed

- `python -m pytest -q`: 13 passed.
- Python compileall: passed.
- Mini App JavaScript `node --check`: passed.
- AES-256-GCM backup round-trip and wrong-key rejection: passed.

## Please independently review

1. Authentication/JWT implementation and Telegram initData verification against current Telegram docs.
2. PostgreSQL migration correctness for both fresh and existing databases, especially duplicate/overlap cleanup and `btree_gist` permissions.
3. Booking concurrency with two simultaneous requests on PostgreSQL.
4. Timezone correctness on the actual hosting runtime and database.
5. Telegram webhook, aiogram version compatibility and Mini App iframe/CSP behavior.
6. Backup pg_dump/pg_restore compatibility with the deployed PostgreSQL major version and restore integrity.
7. Dependency vulnerabilities using `pip-audit` against the resolved dependency set.

## Not yet provider-integrated

- Payme/Click/Uzum payments and subscriptions.
- Persistent cloud gallery storage (currently local filesystem; use persistent volume or object storage).
- Admin approval UI for custom profession requests.
- Shared distributed rate limiting (configure reverse proxy/CDN/Redis).

This source has not been live-tested against a configured Telegram bot, PostgreSQL staging database or Docker host. It is an improved MVP, not a security certification.
