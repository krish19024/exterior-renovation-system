"""Monocular depth: one photo in, one relative depth map out (Depth Anything V2 Small, run locally).

The map drives the 3D view in the browser. It is relative: it says what is nearer, not how many feet away it is, so
no measurement or cost ever uses it.
"""

import io
import threading
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from app.services.ai_models import session
from app.utils.geometry import Polygon, polygon_mask

_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_STD = np.array([0.229, 0.224, 0.225], np.float32)
_SHORT, _LONG, _PATCH = 518, 924, 14
_lock = threading.Lock()


def estimate(rgb: np.ndarray) -> np.ndarray:
    """Relative inverse depth, 0 (far) to 1 (near), at model resolution."""
    h, w = rgb.shape[:2]
    k = min(_SHORT / min(h, w), _LONG / max(h, w))
    nh, nw = (max(round(v * k / _PATCH), 1) * _PATCH for v in (h, w))
    x = cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    out = session("depth").run(None, {"pixel_values": ((x - _MEAN) / _STD).transpose(2, 0, 1)[None]})[0].squeeze()
    low, high = np.percentile(out, (0.5, 99.5))
    near = np.clip((out - low) / max(high - low, 1e-6), 0, 1).astype(np.float32)
    # Grow near objects by a pixel or two, so the stretch behind an edge shows wall and not half a pillar
    return cv2.dilate(near, np.ones((3, 3), np.uint8))


def _grid(near: np.ndarray) -> np.ndarray:
    h, w = near.shape
    rows, cols = np.mgrid[0:h, 0:w]
    return np.stack([cols / w, rows / h, np.ones_like(near)], -1)


def _mask(near: np.ndarray, polygon: Polygon) -> np.ndarray:
    h, w = near.shape
    return polygon_mask([[x * w, y * h] for x, y in polygon], w, h)


def plane_of(near: np.ndarray, kind: str, polygon: Polygon) -> np.ndarray | None:
    """The flat surface behind a marked section: depth = a x + b y + c, or None when it is not flat.

    A flat surface is a linear function of inverse depth over the picture. The plane is the one that fits most pixels,
    so a plant or a lamp in front of a wall does not bend it. Polygons are given in shares of the picture, 0 to 1.
    """
    inner = cv2.erode(_mask(near, polygon), np.ones((5, 5), np.uint8)) > 0
    if inner.sum() < 60:
        return None
    where, value = _grid(near)[inner], near[inner]
    # Between the bars of a railing the model sees what is behind it, so only the nearer half counts
    fits = value >= np.median(value) if kind == "railing" else np.ones(len(value), bool)
    for _ in range(6):
        plane = np.linalg.lstsq(where[fits], value[fits], rcond=None)[0]
        rest = np.abs(value - where @ plane)
        fits = rest <= max(3 * np.median(rest[fits]), 0.01)
    return plane if fits.mean() >= 0.6 and np.median(rest) <= 0.03 else None


def flatten(near: np.ndarray, sections: list[tuple[str, Polygon]]) -> np.ndarray:
    """Make the marked sections flat, because walls are, and smooth the ripples of the model everywhere else."""
    out = cv2.bilateralFilter(near, 9, 0.03, 4)
    grid = _grid(near)
    masks = [(kind, polygon, _mask(near, polygon)) for kind, polygon in sections]
    for kind, polygon, mask in sorted(masks, key=lambda m: np.count_nonzero(m[2]), reverse=True):
        plane = plane_of(near, kind, polygon)
        if plane is None:
            continue
        surface = np.clip(grid @ plane, 0.05, 1).astype(np.float32)
        # The model blurs edges, so the wall also covers the few pixels around it that look farther away
        around = cv2.dilate(mask, np.ones((7, 7), np.uint8)) > 0
        out = np.where((mask > 0) | (around & (near > 0.02) & (near < surface)), surface, out)
    return out


def encode(near: np.ndarray) -> bytes:
    """PNG with the value split over red (high byte) and green (low byte), because 8 bits would show as steps."""
    value = np.round(near * 16383).astype(np.uint16) * 4
    split = np.dstack([value >> 8, value & 255, np.zeros_like(value)]).astype(np.uint8)
    buffer = io.BytesIO()
    Image.fromarray(split).save(buffer, "PNG")
    return buffer.getvalue()


def decode(data: bytes) -> np.ndarray:
    split = np.asarray(Image.open(io.BytesIO(data)).convert("RGB")).astype(np.float32)
    return (split[..., 0] * 256 + split[..., 1]) / 65532


def cached_map(rgb_loader, path: Path) -> np.ndarray:
    with _lock:  # two tabs asking at once must not run the model twice
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            partial = path.with_suffix(".part")
            partial.write_bytes(encode(estimate(rgb_loader())))
            partial.replace(path)
    return decode(path.read_bytes())
