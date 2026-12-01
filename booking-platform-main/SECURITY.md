# Security notes

## Immediate credential incident

The original archive provided for review included a populated `.env` file. Treat every credential in that file as compromised. Revoke/rotate the Telegram bot token, database password, JWT signing secret, webhook secret, storage keys, and any other secrets that were present. Rotating only the JWT secret does not revoke an exposed bot token or database password.

The cleaned project archive excludes `.env`. Do not send secrets in source archives, screenshots, issues, or chat.

## Implemented protections

- Telegram Mini App `initData` HMAC validation, age validation, and duplicate query-key rejection.
- Short-lived signed bearer sessions with issuer, expiry, and role claims.
- Customer booking/history/cancellation identity derived from verified session claims, not request-supplied Telegram IDs.
- Specialist ownership checks on private dashboard, service, schedule, booking status and gallery upload endpoints.
- Booking validation for service ownership, active specialist/service, local schedule, booking horizon, future time and 15-minute grid.
- Specialist-row transaction lock to serialize booking requests; PostgreSQL exclusion constraint is included in the migration for database-level overlap prevention.
- Upload size, extension-independent image decoding, pixel limit and JPEG re-encoding.
- Security headers, strict CORS allowlist and webhook secret header verification.

## Required before production

- Configure a unique strong JWT secret and webhook secret.
- Apply and verify database migration constraints; test concurrency against PostgreSQL.
- Use HTTPS, database TLS, managed backups and a tested restore procedure.
- Add shared rate limiting (e.g. reverse proxy/CDN/Redis) for auth, slots, booking and upload endpoints.
- Use persistent object storage for gallery images if the host filesystem is ephemeral.
- Review privacy/legal requirements, consent and retention for customer notes and contact information.
- Keep one scheduler process or move jobs to a dedicated worker. Do not run the scheduler in multiple API workers.
- Run dependency vulnerability scanning and penetration testing before public launch.

No software can be guaranteed fully secure solely by source review. Production security depends on deployment, secrets, database configuration, monitoring and ongoing updates.
