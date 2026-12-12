"""Fallback OCR service (pypdf text layer + optional Tesseract CLI)."""

from io import BytesIO
import shutil
import subprocess
import tempfile
from pathlib import Path

from pypdf import PdfReader


def extract_text_fallback(file_bytes: bytes, mime_type: str) -> str:
    """Extract raw text from PDF text layer or via Tesseract OCR when available."""
    if mime_type == "application/pdf":
        try:
            reader = PdfReader(BytesIO(file_bytes))
            text = "\n".join(page.extract_text() or "" for page in reader.pages).strip()
            if text:
                return text
        except Exception:
            pass

    tesseract_bin = shutil.which("tesseract")
    if tesseract_bin and mime_type.startswith("image/"):
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp.write(file_bytes)
            tmp_path = Path(tmp.name)
        try:
            proc = subprocess.run(
                [tesseract_bin, str(tmp_path), "stdout", "--psm", "6"],
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip()
        finally:
            tmp_path.unlink(missing_ok=True)

    return ""
