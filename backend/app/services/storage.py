"""Local file storage and content hashing for uploaded invoices."""

import hashlib
import uuid
from pathlib import Path

from app.config import get_settings

ALLOWED_MIME_TYPES: dict[str, str] = {
    "application/pdf": ".pdf",
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
}


def compute_sha256(data: bytes) -> str:
    """Compute SHA-256 hex digest of raw file bytes for idempotency."""
    return hashlib.sha256(data).hexdigest()


def save_uploaded_file(data: bytes, original_filename: str, mime_type: str) -> tuple[str, str]:
    """Persist uploaded invoice bytes to disk and return (file_path, sha256_hash)."""
    settings = get_settings()
    ext = ALLOWED_MIME_TYPES.get(mime_type) or Path(original_filename).suffix or ".pdf"
    file_hash = compute_sha256(data)
    unique_name = f"{file_hash[:16]}_{uuid.uuid4().hex[:8]}{ext}"
    target_path = settings.upload_path / unique_name
    target_path.write_bytes(data)
    return str(target_path), file_hash
