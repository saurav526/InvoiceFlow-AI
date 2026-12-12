"""Field-level symmetric encryption using Fernet (AES-128-CBC + HMAC-SHA256)."""

import base64
import hashlib

from cryptography.fernet import Fernet

from app.core.config import get_settings


def _get_fernet() -> Fernet:
    settings = get_settings()
    if settings.field_encryption_key:
        key_bytes = settings.field_encryption_key.encode("utf-8")
    else:
        digest = hashlib.sha256(settings.jwt_secret_key.encode("utf-8")).digest()
        key_bytes = base64.urlsafe_b64encode(digest)
    return Fernet(key_bytes)


def encrypt_field(plaintext: str | None) -> str | None:
    """Encrypt a sensitive string field for storage."""
    if plaintext is None:
        return None
    return _get_fernet().encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_field(ciphertext: str | None) -> str | None:
    """Decrypt a Fernet-encrypted string field."""
    if ciphertext is None:
        return None
    return _get_fernet().decrypt(ciphertext.encode("ascii")).decode("utf-8")
