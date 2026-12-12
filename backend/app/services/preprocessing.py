"""Image preprocessing: DPI normalization, denoising, and deskewing for scanned invoices."""

from dataclasses import dataclass
from io import BytesIO

import numpy as np
from PIL import Image, ImageFilter, ImageOps


@dataclass
class PreprocessResult:
    """Preprocessed document bytes along with applied transform metadata."""

    data: bytes
    mime_type: str
    applied: bool
    deskew_angle: float = 0.0
    width: int = 0
    height: int = 0


def _estimate_skew_angle(gray: np.ndarray) -> float:
    """Estimate small skew angle (-10..+10 deg) via horizontal projection variance."""
    binary = (gray < 180).astype(np.float32)
    h, w = binary.shape
    if h < 40 or w < 40:
        return 0.0

    # Coarse search over small angles using PIL rotation on a downscaled mask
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
    """Normalize DPI/resolution, denoise, and deskew PNG/JPG invoice scans.

    PDFs are passed through untouched (native multimodal PDF input for Gemini).
    """
    if not mime_type.startswith("image/"):
        return PreprocessResult(data=file_bytes, mime_type=mime_type, applied=False)

    img: Image.Image = ImageOps.exif_transpose(Image.open(BytesIO(file_bytes))).convert("RGB")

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
        width=img.width,
        height=img.height,
    )
