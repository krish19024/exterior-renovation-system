"""Mask-based material overlay (Approach A in the guide).

The photo is never redrawn: outside the selected regions every pixel stays exactly as uploaded. Inside, the new
material replaces the surface colour while the photo's own light and shadow are kept, so the result still
looks like the same house at the same time of day. It is a visual approximation, not a physical render.
"""

from dataclasses import dataclass

import cv2
import numpy as np

from app.services.masks import Shape, build_masks
from app.services.measurement import Scale
from app.services.textures import PX_PER_FT, N, railing_sprite, texture_tile
from app.utils.geometry import fit_quad

RAILING_KINDS = {"glass", "metal_bars", "metal_rails"}


@dataclass
class Finish:
    texture: str
    color: str
    tile_w: float | None = None
    tile_h: float | None = None


def _feather(mask: np.ndarray, sigma: float = 0.9) -> np.ndarray:
    return cv2.GaussianBlur(mask.astype(np.float32), (0, 0), sigma)


def _light(gray: np.ndarray, mask: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """Split a surface into smooth light (edge-preserving) and fine detail, using only pixels in the mask."""
    fill = float(np.median(gray[mask]))
    surface = np.where(mask, gray, fill).astype(np.float32)
    small = cv2.resize(surface, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    small = cv2.bilateralFilter(small, 11, 28, 9)
    smooth = cv2.resize(small, gray.shape[::-1], interpolation=cv2.INTER_LINEAR)
    bright = float(np.percentile(smooth[mask], 75))
    return smooth, surface / np.maximum(smooth, 4), max(bright, 12)


def _texture_coordinates(shape: Shape, scale: Scale, width: int, height: int) -> np.ndarray:
    """3x3 matrix from photo pixels to feet along the surface."""
    if not scale.perspective:
        quad = fit_quad(shape.polygon)
        if quad is not None and shape.type != "roof_edge":
            f = scale.feet_per_pixel()
            tl, tr, br, bl = quad
            w = (np.hypot(*(tr - tl)) + np.hypot(*(br - bl))) / 2 * f
            h = (np.hypot(*(bl - tl)) + np.hypot(*(br - tr))) / 2 * f
            target = np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float32)
            m = cv2.getPerspectiveTransform(quad, target)
            corners = np.array([[*p, 1.0] for p in shape.polygon]) @ m[2]
            if np.min(corners) > 0.05:
                return m
    return scale.matrix


def _lay_texture(finish: Finish, m: np.ndarray, box: tuple[int, int, int, int]) -> np.ndarray:
    x0, y0, x1, y1 = box
    tile = texture_tile(finish.texture, finish.color, finish.tile_w or 2, finish.tile_h or 1)
    xs, ys = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
    w = m[2, 0] * xs + m[2, 1] * ys + m[2, 2]
    u = (m[0, 0] * xs + m[0, 1] * ys + m[0, 2]) / w
    v = (m[1, 0] * xs + m[1, 1] * ys + m[1, 2]) / w
    # Match texture density to photo density first, otherwise fine joints turn into moire
    step = np.median(np.hypot(np.diff(u, axis=1)[:, :], np.diff(v, axis=1))) if x1 - x0 > 1 else 0.05
    size = int(np.clip(N / max(step * PX_PER_FT, 1), 24, N))
    if size < N:
        tile = cv2.resize(np.array(tile), (size, size), interpolation=cv2.INTER_AREA)
    k = PX_PER_FT * size / N
    mu = np.mod(u * k, size).astype(np.float32)
    mv = np.mod(v * k, size).astype(np.float32)
    tile = np.pad(tile, ((0, 2), (0, 2), (0, 0)), mode="wrap")
    return cv2.remap(tile, mu, mv, cv2.INTER_LINEAR)


def _apply_surface(out, gray, mask, shape, finish, scale, exposure):
    ys, xs = np.nonzero(mask)
    if len(xs) < 20:
        return
    h, w = gray.shape
    x0, x1 = max(xs.min() - 4, 0), min(xs.max() + 5, w)
    y0, y1 = max(ys.min() - 4, 0), min(ys.max() + 5, h)
    m, g = mask[y0:y1, x0:x1], gray[y0:y1, x0:x1]
    smooth, detail, bright = _light(g, m)
    shade = np.clip(smooth / bright, 0.22, 1.18) ** 0.92
    detail = np.clip(detail, 0.6, 1.35) ** (0.7 if finish.texture == "flat" else 0.35)
    level = np.clip(bright / exposure, 0.35, 1.0) ** 0.4
    tex = _lay_texture(finish, _texture_coordinates(shape, scale, w, h), (x0, y0, x1, y1))
    new = np.clip(tex * (shade * detail * level)[..., None], 0, 255)
    a = _feather(m)[..., None]
    out[y0:y1, x0:x1] = out[y0:y1, x0:x1] * (1 - a) + new * a


def _apply_railing(out, mask, shape, finish, scale):
    quad = fit_quad(shape.polygon)
    if quad is None:
        pts = np.asarray(shape.polygon, np.float32)
        x0, y0 = pts.min(0)
        x1, y1 = pts.max(0)
        quad = np.array([[x0, y0], [x1, y0], [x1, y1], [x0, y1]], np.float32)
    h, w = mask.shape
    length = max(float(np.hypot(*(quad[1] - quad[0]))) * scale.feet_per_pixel(), 1.0)
    px_h = int(np.clip(np.hypot(*(quad[3] - quad[0])) * 2, 90, 400))
    sprite = railing_sprite(finish.texture, finish.color, length, px_h)
    sh, sw = sprite.shape[:2]
    m = cv2.getPerspectiveTransform(np.array([[0, 0], [sw, 0], [sw, sh], [0, sh]], np.float32), quad)
    sprite[..., :3] *= sprite[..., 3:] / 255  # premultiply so edges do not darken
    # Shrink before warping: warpPerspective does not filter when it minifies
    factor = max(1.0, sw / max(float(np.hypot(*(quad[1] - quad[0]))), 1))
    if factor > 1.3:
        s = cv2.resize(sprite, (max(int(sw / factor), 8), max(int(sh / factor), 8)), interpolation=cv2.INTER_AREA)
        m = m @ np.diag([sw / s.shape[1], sh / s.shape[0], 1.0])
        sprite = s
    warped = cv2.warpPerspective(sprite, m, (w, h), flags=cv2.INTER_LINEAR)
    # Hide the old railing: mix a heavy blur of what stood there with colour drawn in from around the edges.
    # Only slow colour changes survive these blurs, so a quarter-size copy gives the same result much faster
    k = max(int(np.sqrt(mask.sum()) / 7), 5) | 1
    f = 4 if k > 12 else 1
    ks = max(k // f, 3) | 1
    small = cv2.resize(out, (max(w // f, 1), max(h // f, 1)), interpolation=cv2.INTER_AREA)
    m_small = cv2.resize(mask.astype(np.uint8), small.shape[1::-1], interpolation=cv2.INTER_NEAREST)
    soft = cv2.GaussianBlur(cv2.medianBlur(np.clip(small, 0, 255).astype(np.uint8), min(ks, 31)), (0, 0), k / f)
    ring = cv2.dilate(m_small, np.ones((ks, ks), np.uint8)) > 0
    ring = (ring & ~(cv2.dilate(m_small, np.ones((3, 3), np.uint8)) > 0)).astype(np.float32)
    weight = cv2.GaussianBlur(ring, (0, 0), k * 1.5 / f)[..., None]
    around = cv2.GaussianBlur(small * ring[..., None], (0, 0), k * 1.5 / f) / np.maximum(weight, 1e-4)
    known = np.clip(weight * 200, 0, 1) * 0.8
    soft = cv2.resize((soft * (1 - known) + around * known).astype(np.float32), (w, h))
    a = _feather(mask)[..., None]
    out[:] = out * (1 - a) + soft * a
    alpha = warped[..., 3:] / 255 * a
    out[:] = out * (1 - alpha) + warped[..., :3] * a


def render_overlay(photo_rgb: np.ndarray, shapes: list[Shape], finishes: dict[str, Finish], scale: Scale) -> np.ndarray:
    """Return a new image with each region's finish applied. `finishes` is keyed by region id."""
    h, w = photo_rgb.shape[:2]
    masks = build_masks(shapes, w, h)
    out = photo_rgb.astype(np.float32).copy()
    gray = cv2.cvtColor(photo_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)
    exposure = float(np.percentile(gray, 92))
    touched = np.zeros((h, w), bool)
    railings = []
    for s in shapes:
        finish = finishes.get(s.id)
        if finish is None or s.type in ("window", "door"):
            continue
        touched |= masks.full[s.id] if s.type == "railing" else masks.owned[s.id]
        if s.type == "railing" or finish.texture in RAILING_KINDS:
            railings.append((s, finish))
        else:
            _apply_surface(out, gray, masks.owned[s.id], s, finish, scale, exposure)
    for s, finish in railings:
        # Work on the area around the railing only. The blurs reach at most a few kernel widths past its edge
        ys, xs = np.nonzero(masks.full[s.id])
        if not len(xs):
            continue
        pad = int(np.sqrt(len(xs)) / 7 * 6) + 40
        x0, x1 = max(xs.min() - pad, 0), min(xs.max() + pad, w)
        y0, y1 = max(ys.min() - pad, 0), min(ys.max() + pad, h)
        local = Shape(s.id, s.type, [[x - x0, y - y0] for x, y in s.polygon])
        _apply_railing(out[y0:y1, x0:x1], masks.full[s.id][y0:y1, x0:x1], local, finish, scale)
    result = np.clip(out, 0, 255).astype(np.uint8)
    # Guarantee: anything more than 3 px outside a selected region is byte-identical to the photo
    zone = cv2.dilate(touched.astype(np.uint8), np.ones((7, 7), np.uint8)) > 0
    result[~zone] = photo_rgb[~zone]
    return result
