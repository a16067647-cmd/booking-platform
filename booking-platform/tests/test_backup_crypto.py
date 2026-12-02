"""Regression tests for encrypted backup integrity."""
import os
from pathlib import Path

import pytest

from core.backup import _encrypt_file, decrypt_file


def test_encrypted_backup_round_trip(tmp_path: Path):
    source = tmp_path / "source.dump"
    encrypted = tmp_path / "backup.dump.enc"
    restored = tmp_path / "restored.dump"
    original = os.urandom(1_200_000)
    key = os.urandom(32)
    source.write_bytes(original)
    _encrypt_file(source, encrypted, key)
    decrypt_file(encrypted, restored, key)
    assert restored.read_bytes() == original
    assert encrypted.stat().st_mode & 0o777 == 0o600


def test_encrypted_backup_rejects_wrong_key(tmp_path: Path):
    source = tmp_path / "source.dump"
    encrypted = tmp_path / "backup.dump.enc"
    restored = tmp_path / "restored.dump"
    source.write_bytes(b"test backup data")
    _encrypt_file(source, encrypted, os.urandom(32))
    with pytest.raises(Exception):
        decrypt_file(encrypted, restored, os.urandom(32))
