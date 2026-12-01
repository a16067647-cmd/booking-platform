"""Create an encrypted PostgreSQL backup. Requires pg_dump on PATH."""
import asyncio
from core.backup import create_backup

if __name__ == "__main__":
    path = asyncio.run(create_backup())
    print(f"Encrypted backup created: {path}")
