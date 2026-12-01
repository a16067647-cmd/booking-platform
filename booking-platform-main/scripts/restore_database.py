"""Restore an encrypted backup. This replaces objects in the configured database."""
import argparse
import os
import subprocess
import tempfile
from pathlib import Path

from core.backup import _connection_details, _pgpass_escape, decrypt_file, encryption_key


def main():
    parser = argparse.ArgumentParser(description="Restore encrypted Booking Platform database backup")
    parser.add_argument("backup", type=Path, help="Path to .dump.enc backup")
    parser.add_argument("--confirm", action="store_true", help="Required confirmation; target database objects will be replaced")
    args = parser.parse_args()
    if not args.confirm:
        parser.error("Restore is destructive. Re-run with --confirm after verifying the target database and backup.")
    if not args.backup.is_file():
        parser.error("Backup file does not exist")
    host, port, database, username, password, sslmode = _connection_details()
    with tempfile.TemporaryDirectory(prefix="booking-restore-") as temp_dir:
        temp = Path(temp_dir)
        dump = temp / "restore.dump"
        passfile = temp / "pgpass"
        passfile.write_text(f"{_pgpass_escape(host)}:{_pgpass_escape(port)}:{_pgpass_escape(database)}:{_pgpass_escape(username)}:{_pgpass_escape(password)}\n")
        passfile.chmod(0o600)
        decrypt_file(args.backup.resolve(), dump, encryption_key())
        env = os.environ.copy()
        env["PGPASSFILE"] = str(passfile)
        if sslmode:
            allowed_ssl = {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}
            env["PGSSLMODE"] = str(sslmode) if str(sslmode) in allowed_ssl else "require"
        command = ["pg_restore", "--host", host, "--port", port, "--username", username, "--dbname", database,
                   "--clean", "--if-exists", "--no-owner", "--no-acl", "--single-transaction", "--exit-on-error", "--no-password", str(dump)]
        subprocess.run(command, env=env, check=True)
    print("Database restore completed.")

if __name__ == "__main__":
    main()
