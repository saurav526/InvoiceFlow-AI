"""File validation: MIME type, magic-byte verification, size limits, and malware scan hook."""

from app.core.config import get_settings

MAGIC_SIGNATURES: dict[str, tuple[bytes, ...]] = {
    "application/pdf": (b"%PDF-",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/jpg": (b"\xff\xd8\xff",),
}

EICAR_SIGNATURE = b"X5O!P%@AP[4\\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


def scan_for_malware(data: bytes) -> tuple[bool, str]:
    """Malware scan hook checking known test signatures and executable payloads."""
    if EICAR_SIGNATURE in data:
        return False, "Malware signature detected (EICAR)"
    if data.startswith(b"MZ") or data.startswith(b"\x7fELF"):
        return False, "Executable binary rejected"
    return True, "Clean"


def validate_uploaded_file(data: bytes, mime_type: str) -> tuple[bool, str]:
    """Validate uploaded invoice bytes against size, MIME type, magic bytes, and malware scan."""
    settings = get_settings()
    if not data:
        return False, "Empty file uploaded"
    if len(data) > settings.max_upload_size_bytes:
        return False, f"File exceeds max size of {settings.max_upload_size_bytes} bytes"

    norm_mime = mime_type.lower().strip()
    sigs = MAGIC_SIGNATURES.get(norm_mime)
    if sigs is None:
        return False, "Unsupported file type. Upload PDF, PNG, or JPG."

    if not any(data.startswith(sig) for sig in sigs):
        return False, f"File contents do not match declared MIME type {norm_mime}"

    return scan_for_malware(data)
