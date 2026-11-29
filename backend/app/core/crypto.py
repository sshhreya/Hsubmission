"""Symmetric encryption for secrets stored in the database (WooCommerce keys)."""
import base64
import hashlib
import secrets
from pathlib import Path

from cryptography.fernet import Fernet

from app.core.config import settings

_KEYFILE = Path(".pulse_secret")


def _fernet() -> Fernet:
    raw = settings.secret_key
    if not raw:
        if not _KEYFILE.exists():
            _KEYFILE.write_text(secrets.token_urlsafe(48))
            try:
                _KEYFILE.chmod(0o600)
            except OSError:
                pass
        raw = _KEYFILE.read_text().strip()
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(raw.encode()).digest()))


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(token: str) -> str:
    return _fernet().decrypt(token.encode()).decode()
