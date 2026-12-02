"""Encrypted PostgreSQL backups using pg_dump and AES-256-GCM."""
import asyncio
import base64
import logging
import os
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import unquote
from uuid import uuid4

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from sqlalchemy.engine import make_url

from core.config import settings

logger = logging.getLogger(__name__)
BACKUP_DIR = Path(os.getenv("BACKUP_DIR", "backups")).resolve()
MAGIC = b"BKP1"
CHUNK = 1024 * 1024


def encryption_key() -> bytes:
    raw = settings.backup_encryption_key.strip()
    if not raw:
        raise RuntimeError("BACKUP_ENCRYPTION_KEY is not configured")
    try:
        key = bytes.fromhex(raw)
    except ValueError:
        try:
            key = base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4))
        except Exception as exc:
            raise RuntimeError("Backup key must be 32-byte hex or base64") from exc
    if len(key) != 32:
        raise RuntimeError("Backup key must decode to exactly 32 bytes")
    return key


def _pgpass_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace(":", "\\:").replace("\n", "")


def _connection_details():
    url = make_url(settings.database_url)
    if not url.host or not url.database or not url.username:
        raise RuntimeError("DATABASE_URL must include host, database and username")
    host = url.host
    port = str(url.port or 5432)
    database = unquote(url.database)
    username = unquote(url.username)
    password = unquote(url.password or "")
    sslmode = url.query.get("sslmode") or url.query.get("ssl")
    return host, port, database, username, password, sslmode


def _encrypt_file(source: Path, destination: Path, key: bytes):
    nonce = os.urandom(12)
    encryptor = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    with source.open("rb") as src, temporary.open("wb") as dst:
        dst.write(MAGIC + nonce)
        while True:
            chunk = src.read(CHUNK)
            if not chunk:
                break
            dst.write(encryptor.update(chunk))
        dst.write(encryptor.finalize())
        dst.write(encryptor.tag)
        dst.flush()
        os.fsync(dst.fileno())
    temporary.chmod(0o600)
    os.replace(temporary, destination)


def decrypt_file(source: Path, destination: Path, key: bytes):
    size = source.stat().st_size
    if size < len(MAGIC) + 12 + 16:
        raise ValueError("Backup file is too small")
    with source.open("rb") as src:
        if src.read(4) != MAGIC:
            raise ValueError("Unknown backup format")
        nonce = src.read(12)
        src.seek(-16, os.SEEK_END)
        tag = src.read(16)
        src.seek(16)
        remaining = size - 16 - 16
        decryptor = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
        with destination.open("wb") as dst:
            while remaining:
                chunk = src.read(min(CHUNK, remaining))
                if not chunk:
                    raise ValueError("Truncated backup")
                remaining -= len(chunk)
                dst.write(decryptor.update(chunk))
            dst.write(decryptor.finalize())


async def create_backup() -> Path:
    key = encryption_key()
    host, port, database, username, password, sslmode = _connection_details()
    BACKUP_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    BACKUP_DIR.chmod(0o700)
    stamp = datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
    output = BACKUP_DIR / f"booking-{stamp}-{uuid4().hex[:8]}.dump.enc"
    with tempfile.TemporaryDirectory(prefix="booking-backup-") as temp_dir:
        temp = Path(temp_dir)
        dump = temp / "database.dump"
        passfile = temp / "pgpass"
        passfile.write_text(f"{_pgpass_escape(host)}:{_pgpass_escape(port)}:{_pgpass_escape(database)}:{_pgpass_escape(username)}:{_pgpass_escape(password)}\n")
        passfile.chmod(0o600)
        env = os.environ.copy()
        env["PGPASSFILE"] = str(passfile)
        if sslmode:
            allowed_ssl = {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}
            env["PGSSLMODE"] = str(sslmode) if str(sslmode) in allowed_ssl else "require"
        command = ["pg_dump", "--host", host, "--port", port, "--username", username, "--dbname", database,
                   "--format=custom", "--no-owner", "--no-acl", "--file", str(dump), "--no-password"]
        process = await asyncio.create_subprocess_exec(*command, env=env, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        try:
            _, stderr = await asyncio.wait_for(process.communicate(), timeout=1800)
        except asyncio.TimeoutError:
            process.kill()
            await process.wait()
            raise RuntimeError("pg_dump timed out")
        if process.returncode != 0:
            raise RuntimeError(f"pg_dump failed: {stderr.decode(errors='replace')[-1000:]}")
        await asyncio.to_thread(_encrypt_file, dump, output, key)
    retention_days = int(os.getenv("BACKUP_RETENTION_DAYS", "7"))
    cutoff = datetime.utcnow() - timedelta(days=max(1, retention_days))
    for old in BACKUP_DIR.glob("booking-*.dump.enc"):
        if datetime.utcfromtimestamp(old.stat().st_mtime) < cutoff:
            old.unlink(missing_ok=True)
    logger.info("Encrypted database backup completed: %s", output.name)
    return output
