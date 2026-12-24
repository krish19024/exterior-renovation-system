"""Upload validation and safe storage of photographs."""

import io
import uuid
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import get_settings

# MPO is what many phones save as .jpg: a normal JPEG with extra pictures behind it. Only the first is used
_FORMATS = {"JPEG": ".jpg", "MPO": ".jpg", "PNG": ".png"}


class ImageRejected(ValueError):
    def __init__(self, code: str, message: str, hint: str):
        super().__init__(message)
        self.code, self.hint = code, hint


def _open(data: bytes) -> Image.Image:
    s = get_settings()
    try:
        img = Image.open(io.BytesIO(data))
        fmt = img.format
        # The size is read from the header, before the pixels are unpacked
        if fmt in _FORMATS and img.width * img.height > s.max_megapixels * 1_000_000:
            raise ImageRejected(
                "too_large", f"This photo is larger than {s.max_megapixels} megapixels.", "Export a smaller copy."
            )
        if fmt in _FORMATS:
            img.load()
    except ImageRejected:
        raise
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, Image.DecompressionBombError) as e:
        raise ImageRejected(
            "unreadable", "This file could not be opened as a photo.", "It may be damaged. Try another copy."
        ) from e
    if fmt not in _FORMATS:
        raise ImageRejected("bad_type", "Only JPG and PNG photos are supported.", "Save the photo as JPG and retry.")
    return img


def assess_quality(rgb: np.ndarray, original_size: tuple[int, int]) -> dict:
    """Basic exposure and focus checks. They do not judge whether the photo is architecturally suitable."""
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    # Compare focus at one fixed size, otherwise large photos always look sharper
    k = 800 / max(gray.shape)
    probe = cv2.resize(gray, None, fx=k, fy=k, interpolation=cv2.INTER_AREA if k < 1 else cv2.INTER_CUBIC)
    sharpness = float(cv2.Laplacian(probe, cv2.CV_64F).var())
    brightness = float(gray.mean())
    dark, blown = float((gray < 25).mean()), float((gray > 250).mean())
    contrast = float(gray.std())
    if brightness < 32 or dark > 0.75:
        raise ImageRejected("too_dark", "This photo is too dark.", "Take it in daylight with the sun behind you.")
    if brightness > 243 or blown > 0.8:
        raise ImageRejected("overexposed", "This photo is overexposed.", "Avoid shooting towards the sun.")
    if contrast < 8 or sharpness < 12:
        raise ImageRejected("blurred", "This photo is too blurred to use.", "Hold still, tap to focus and retake it.")
    warnings = []
    if brightness < 65:
        warnings.append("The photo is quite dark, so material colours may look dull.")
    if blown > 0.35:
        warnings.append("Large areas are overexposed. Wall detail there is lost.")
    if sharpness < 70:
        warnings.append("The photo is slightly soft. Outlines may need more manual correction.")
    if min(original_size) < 720:
        warnings.append("Low resolution. A photo at least 1280 px wide gives better results.")
    return {
        "brightness": round(brightness, 1),
        "sharpness": round(sharpness, 1),
        "contrast": round(contrast, 1),
        "warnings": warnings,
    }


def validate_and_store(data: bytes, project_id: str) -> dict:
    s = get_settings()
    if not data:
        raise ImageRejected("empty", "The file is empty.", "Choose the photo again.")
    if len(data) > s.max_upload_mb * 1024 * 1024:
        raise ImageRejected("too_large", f"This photo is larger than {s.max_upload_mb} MB.", "Use a smaller copy.")
    img = _open(data)
    ext = _FORMATS[img.format]
    img = ImageOps.exif_transpose(img)
    if img.mode.startswith("I"):  # 16-bit greyscale; convert() would clip it to white
        img = Image.fromarray((np.asarray(img).astype(np.float32) / 257).clip(0, 255).astype(np.uint8))
    if img.width < s.min_width or img.height < s.min_height:
        raise ImageRejected(
            "too_small",
            f"Image resolution is too low ({img.width} x {img.height}).",
            f"Use a photo of at least {s.min_width} x {s.min_height} pixels.",
        )
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        img = Image.alpha_composite(Image.new("RGBA", img.size, "white"), img)
    img = img.convert("RGB")
    size = img.size
    working = img.copy()
    working.thumbnail((s.working_max_side, s.working_max_side), Image.Resampling.LANCZOS)
    quality = assess_quality(np.asarray(working), size)

    stem = f"{project_id}_{uuid.uuid4().hex[:8]}"
    s.uploads_dir.mkdir(parents=True, exist_ok=True)
    original, copy = f"{stem}_original{ext}", f"{stem}_working.jpg"
    (s.uploads_dir / original).write_bytes(data)
    # Saving from pixels drops EXIF, including any GPS position of the house
    working.save(s.uploads_dir / copy, quality=93)
    return {
        "original_path": original,
        "working_path": copy,
        "width": working.width,
        "height": working.height,
        "quality": {**quality, "original_width": size[0], "original_height": size[1]},
    }


def load_rgb(path: Path) -> np.ndarray:
    with Image.open(path) as img:
        return np.asarray(img.convert("RGB"))


def save_rgb(rgb: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgb).save(path, quality=93)


def remove(folder: Path, *names: str | None) -> None:
    for name in names:
        if name:
            (folder / name).unlink(missing_ok=True)
