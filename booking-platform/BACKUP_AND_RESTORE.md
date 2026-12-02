# Encrypted backup and restore

## Configure

- Set `BACKUP_ENCRYPTION_KEY` to exactly 32 random bytes encoded as 64 hexadecimal characters. Generate it securely with `openssl rand -hex 32`.
- Keep this key outside the database and outside source control. If it is lost, encrypted backups cannot be restored.
- The container installs PostgreSQL client tools. Confirm `pg_dump --version` is compatible with your PostgreSQL server major version.
- Set `BACKUP_DIR` to a persistent volume if the hosting filesystem is ephemeral. Default is `backups/`. `BACKUP_RETENTION_DAYS` defaults to 7.

## Automated backup

The scheduler attempts an encrypted custom-format `pg_dump` every night at 03:00 in the configured application timezone. It writes AES-256-GCM encrypted files and removes local encrypted backups older than the retention period. A missing key or failed dump is logged; it does not stop the API.

Do not rely on local backups as the only backup copy. Enable managed PostgreSQL backups and periodically test restoring them.

## Manual backup

Run `python -m scripts.backup_database`. The command requires `pg_dump`, a reachable database and `BACKUP_ENCRYPTION_KEY`.

## Restore

Restoring is destructive and replaces database objects in the configured target database. First create a fresh target database or take a current backup. Then run `python -m scripts.restore_database path/to/booking-....dump.enc --confirm`. The script decrypts to a temporary directory and invokes `pg_restore` in a single transaction. Confirm that the target database URL is correct before proceeding.
