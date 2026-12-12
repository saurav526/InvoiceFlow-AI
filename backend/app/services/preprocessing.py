"""Image & PDF preprocessing: auto-rotate, DPI normalization, denoising, deskew, multi-page."""

from dataclasses import dataclass
from io import BytesIO

import numpy as np
from PIL import Image, ImageFilter, ImageOps
from pypdf import PdfReader


@dataclass
class PreprocessResult:
    """Preprocessed document bytes along with applied transform metadata."""

    data: bytes
    mime_type: str
    applied: bool
    deskew_angle: float = 0.0
    rotated_degrees: int = 0
    page_count: int = 1
    width: int = 0
    height: int = 0


def _auto_rotate_portrait_if_needed(img: Image.Image) -> tuple[Image.Image, int]:
    """Rotate 90/270 degrees if an invoice scan is sideways (landscape with vertical text lines)."""
    w, h = img.size
    if w <= h * 1.15:
        return img, 0

    gray = np.asarray(img.convert("L").resize((300, 220)), dtype=np.float32)
    binary = (gray < 180).astype(np.float32)
    horiz_var = float(np.var(binary.sum(axis=1)))
    vert_var = float(np.var(binary.sum(axis=0)))
    # If vertical projection has higher variance than horizontal, text lines are vertical -> rotate 90
    if vert_var > horiz_var * 1.25:
        return img.rotate(90, expand=True), 90
    return img, 0


def _estimate_skew_angle(gray: np.ndarray) -> float:
    """Estimate small skew angle (-10..+10 deg) via horizontal projection variance."""
    binary = (gray < 180).astype(np.float32)
    h, w = binary.shape
    if h < 40 or w < 40:
        return 0.0

    small = Image.fromarray((binary * 255).astype(np.uint8)).resize(
        (min(300, w), min(400, h)),
        Image.Resampling.NEAREST,
    )
    best_angle = 0.0
    best_score = -1.0
    for angle in (-4.0, -2.0, -1.0, 0.0, 1.0, 2.0, 4.0):
        rotated = np.asarray(small.rotate(angle, fillcolor=0), dtype=np.float32)
        row_sums = rotated.sum(axis=1)
        score = float(np.var(row_sums))
        if score > best_score:
            best_score = score
            best_angle = angle
    return best_angle


def preprocess_invoice_document(file_bytes: bytes, mime_type: str) -> PreprocessResult:
    """Preprocess PNG/JPG scans (auto-rotate, DPI normalize, denoise, deskew) and inspect PDF pages."""
    if mime_type == "application/pdf":
        page_count = 1
        try:
            reader = PdfReader(BytesIO(file_bytes))
            page_count = max(1, len(reader.pages))
        except Exception:
            pass
        return PreprocessResult(
            data=file_bytes,
            mime_type=mime_type,
            applied=False,
            page_count=page_count,
        )

    if not mime_type.startswith("image/"):
        return PreprocessResult(data=file_bytes, mime_type=mime_type, applied=False)

    img: Image.Image = ImageOps.exif_transpose(Image.open(BytesIO(file_bytes))).convert("RGB")
    img, rotated_deg = _auto_rotate_portrait_if_needed(img)

    # DPI / resolution normalization: ensure longest edge is between 1200 and 2200 px
    w, h = img.size
    longest = max(w, h)
    if longest < 1200:
        scale = 1200.0 / max(longest, 1)
        img = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)
    elif longest > 2200:
        scale = 2200.0 / longest
        img = img.resize((int(w * scale), int(h * scale)), Image.Resampling.LANCZOS)

    # Light denoise via 3x3 median filter
    img = img.filter(ImageFilter.MedianFilter(size=3))

    # Estimate and correct skew
    gray = np.asarray(img.convert("L"))
    angle = _estimate_skew_angle(gray)
    if abs(angle) > 0.5:
        img = img.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=(255, 255, 255))

    out = BytesIO()
    img.save(out, format="PNG", dpi=(300, 300))
    return PreprocessResult(
        data=out.getvalue(),
        mime_type="image/png",
        applied=True,
        deskew_angle=angle,
        rotated_degrees=rotated_deg,
        page_count=1,
        width=img.width,
        height=img.height,
    )
