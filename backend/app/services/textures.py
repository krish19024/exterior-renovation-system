"""Procedural material textures. Generated in code, so there are no third-party image rights to manage.

Every texture tile is a repeating square of TILE_FT x TILE_FT feet. That lets the renderer draw a 2 ft tile
as 2 ft on the actual house once the photo scale is known.
"""

from functools import lru_cache

import cv2
import numpy as np

TILE_FT = 16
PX_PER_FT = 48
N = TILE_FT * PX_PER_FT


def hex_to_rgb(value: str) -> np.ndarray:
    v = value.lstrip("#")
    return np.array([int(v[i : i + 2], 16) for i in (0, 2, 4)], np.float32)


def _noise(rng, sigma_x: float, sigma_y: float | None = None) -> np.ndarray:
    """Seamless blurred noise in about -1..1."""
    img = rng.standard_normal((N, N)).astype(np.float32)
    pad = 128
    img = np.pad(img, pad, mode="wrap")
    img = cv2.GaussianBlur(img, (0, 0), sigmaX=sigma_x, sigmaY=sigma_y or sigma_x)[pad:-pad, pad:-pad]
    return np.clip(img / (img.std() * 2.5 + 1e-6), -1, 1)


def _paint(base: np.ndarray, value: np.ndarray) -> np.ndarray:
    return np.clip(base[None, None] * value[..., None], 0, 255)


def _courses(rng, rows: list[int], widths: tuple[int, int], joint: int, spread: float):
    """Rows of blocks with random lengths. Returns brightness, joint mask and a per-block hue shift."""
    value, hue = np.ones((N, N), np.float32), np.zeros((N, N), np.float32)
    joints = np.zeros((N, N), np.float32)
    y = 0
    for h in rows:
        cuts, x = [], 0
        while x < N:
            cuts.append(x)
            x += int(rng.integers(*widths))
        if N - cuts[-1] < widths[0] // 2 and len(cuts) > 1:
            cuts.pop()
        shift = int(rng.integers(0, N))
        row_v, row_h, row_j = np.ones(N, np.float32), np.zeros(N, np.float32), np.zeros(N, np.float32)
        for a, b in zip(cuts, cuts[1:] + [N], strict=True):
            row_v[a:b] = 1 + rng.uniform(-spread, spread)
            row_h[a:b] = rng.uniform(-1, 1)
            row_j[a : a + joint] = 1
        value[y : y + h] = np.roll(row_v, shift)
        hue[y : y + h] = np.roll(row_h, shift)
        joints[y : y + h] = np.roll(row_j, shift)
        joints[y : y + joint] = 1
        # lit top edge, shadow at the bottom edge
        value[y + joint : y + joint + 1] *= 1.12
        value[y + h - 2 : y + h] *= 0.72
        y += h
    return value, joints, hue


def _rows(rng, choices: list[int]) -> list[int]:
    rows, total = [], 0
    while total < N:
        h = int(rng.choice(choices))
        h = min(h, N - total)
        if N - total - h < min(choices):
            h = N - total
        rows.append(h)
        total += h
    return rows


def _tinted(base, value, hue, amount):
    img = _paint(base, value)
    img[..., 0] *= 1 + hue * amount
    img[..., 2] *= 1 - hue * amount
    return np.clip(img, 0, 255)


def _make(kind: str, color: str, tile_w: float, tile_h: float) -> np.ndarray:
    rng = np.random.default_rng(7)
    base = hex_to_rgb(color)
    fine = _noise(rng, 0.8)

    if kind == "ledgestone":
        value, joints, hue = _courses(rng, _rows(rng, [8, 11, 14, 17]), (36, 110), 2, 0.2)
        value = value * (1 + 0.09 * _noise(rng, 5, 1.2) + 0.05 * fine)
        return _tinted(base, value * (1 - 0.62 * joints), hue, 0.05)

    if kind == "rubble":
        count = 420
        pts = rng.integers(0, N, (count, 2))
        big = np.full((3 * N, 3 * N), 255, np.uint8)
        for dx in range(3):
            for dy in range(3):
                big[pts[:, 1] + dy * N, pts[:, 0] + dx * N] = 0
        crop = slice(N // 2, N // 2 + 2 * N)
        _, labels = cv2.distanceTransformWithLabels(big[crop, crop], cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
        labels = labels[N // 2 : N // 2 + N, N // 2 : N // 2 + N]
        edge = (labels != np.roll(labels, 1, 0)) | (labels != np.roll(labels, 1, 1))
        wrapped = np.pad((~edge).astype(np.uint8), 32, mode="wrap")
        dist = cv2.distanceTransform(wrapped, cv2.DIST_L2, 5)[32:-32, 32:-32]
        # The same stone gets the same tone on both sides of the repeat because tone comes from its seed
        tone = rng.uniform(-1, 1, labels.max() + 1).astype(np.float32)[labels]
        body = np.clip(dist / 9, 0, 1)
        value = (0.78 + 0.26 * body) * (1 + 0.16 * tone) * (1 + 0.08 * _noise(rng, 3) + 0.05 * fine)
        img = _tinted(base, value, tone, 0.06)
        mortar = np.clip(1 - dist / 2.4, 0, 1)[..., None]
        return img * (1 - mortar) + np.array([196, 189, 176], np.float32) * 0.86 * mortar

    if kind in ("tile", "acp"):
        w = tile_w if kind == "tile" else 4
        h = tile_h if kind == "tile" else 2
        # Snap so that whole tiles fit the repeat
        nx, ny = max(1, round(TILE_FT / w)), max(1, round(TILE_FT / h))
        xs = np.arange(N) * nx / N
        ys = np.arange(N) * ny / N
        jx, jy = (xs % 1) * N / nx, (ys % 1) * N / ny
        joint = np.maximum.outer((jy < 2).astype(np.float32), (jx < 2).astype(np.float32))
        tone = rng.uniform(-1, 1, (ny, nx)).astype(np.float32)[ys.astype(int)[:, None], xs.astype(int)[None]]
        if kind == "tile":
            value = 1 + 0.035 * tone + 0.05 * _noise(rng, 22, 7) + 0.02 * fine
            return _paint(base, value * (1 - 0.28 * joint))
        value = 1 + 0.015 * tone + 0.03 * np.linspace(1, -1, N)[:, None]
        return _paint(base, value * (1 - 0.5 * joint))

    if kind == "brick":
        nx, ny = max(1, round(TILE_FT / tile_w)), 2 * max(1, round(TILE_FT / tile_h / 2))
        yi = (np.arange(N) * ny // N).astype(int)
        jy = (np.arange(N) * ny / N % 1) * N / ny < 2
        offset = np.where(yi % 2, 0.5, 0)[:, None]
        xf = np.arange(N)[None] * nx / N + offset
        joint = ((xf % 1) * N / nx < 2) | jy[:, None]
        tone = rng.uniform(-1, 1, (ny, nx)).astype(np.float32)[yi[:, None], xf.astype(int) % nx]
        value = 1 + 0.15 * tone + 0.07 * _noise(rng, 1.5) + 0.04 * fine
        img = _tinted(base, value, tone, 0.05)
        j = joint[..., None].astype(np.float32)
        return img * (1 - j) + np.array([188, 180, 168], np.float32) * j

    if kind == "stucco":
        bump = _noise(rng, 2.6) + 0.6 * _noise(rng, 1.2)
        light = bump - np.roll(bump, (2, 2), (0, 1))  # lit from the top left
        return _paint(base, 1 + 0.2 * light + 0.04 * _noise(rng, 30))

    if kind == "groove":
        x = np.arange(N) % 8
        ridge = np.array([0.72, 0.88, 1.0, 1.05, 1.06, 1.04, 0.98, 0.86], np.float32)[x]
        return _paint(base, ridge[None] * (1 + 0.05 * _noise(rng, 1, 14) + 0.02 * fine))

    if kind == "concrete":
        value = 1 + 0.07 * _noise(rng, 40) + 0.04 * _noise(rng, 9) + 0.02 * fine
        step = 4 * PX_PER_FT
        lines = np.arange(N) % step < 2
        value[lines, :] *= 0.85
        value[:, lines] *= 0.85
        yy, xx = np.mgrid[0:N, 0:N]
        dx = np.minimum((xx - 40) % step, (40 - xx) % step)
        dy = np.minimum((yy - 40) % (step // 2), (40 - yy) % (step // 2))
        value[dx**2 + dy**2 < 9] *= 0.6
        return _paint(base, value)

    if kind == "wood":
        board = PX_PER_FT // 2
        idx = np.arange(N) // board
        tone = rng.uniform(-1, 1, N // board).astype(np.float32)[idx][:, None]
        grain = _noise(rng, 45, 1.1)
        value = (1 + 0.12 * tone + 0.16 * grain + 0.07 * _noise(rng, 60, 4)).astype(np.float32)
        value[np.arange(N) % board < 2] *= 0.5
        return _paint(base, value)

    if kind == "louvre":
        x = np.arange(N) % 12
        profile = np.where(x < 4, 0.42, np.where(x < 5, 1.18, np.where(x > 10, 0.8, 1.0))).astype(np.float32)
        return _paint(base, profile[None] * (1 + 0.08 * _noise(rng, 1, 40)))

    return _paint(base, 1 + 0.012 * fine)  # flat paint


@lru_cache(maxsize=48)
def texture_tile(kind: str, color: str, tile_w: float = 2, tile_h: float = 1) -> np.ndarray:
    """RGB float32 tile, 0..255."""
    img = _make(kind, color, tile_w or 2, tile_h or 1).astype(np.float32)
    img.setflags(write=False)
    return img


def railing_sprite(kind: str, color: str, length_ft: float, px_h: int = 240) -> np.ndarray:
    """RGBA picture of a straight railing, 3.3 ft high, `length_ft` long."""
    ppf = px_h / 3.3
    w = int(min(max(length_ft * ppf, 60), 6000))
    img = np.zeros((px_h, w, 4), np.float32)
    base = hex_to_rgb(color)

    def bar(y0, y1, x0, x1, tone=1.0, alpha=255.0, rgb=base):
        y0, y1, x0, x1 = (int(max(v, 0)) for v in (y0, y1, x0, x1))
        img[y0:y1, x0:x1, :3] = np.clip(rgb * tone, 0, 255)
        img[y0:y1, x0:x1, 3] = alpha

    steel = np.array([176, 183, 186], np.float32)
    bays = max(1, round(length_ft / 4))
    posts = np.linspace(0, w - 8, bays + 1)
    if kind == "glass":
        bar(8, px_h - 4, 0, w, alpha=105)
        xx, yy = np.meshgrid(np.arange(w), np.arange(px_h))
        sheen = ((xx + yy * 0.9) % (4 * ppf)) < 0.7 * ppf
        img[..., :3][sheen] = np.clip(img[..., :3][sheen] + 26, 0, 255)
        for x in posts:
            bar(0, px_h, x, x + 7, rgb=steel)
            bar(0, px_h, x + 5, x + 7, 0.7, rgb=steel)
        bar(0, 11, 0, w, rgb=steel)
        bar(9, 11, 0, w, 0.65, rgb=steel)
    else:
        if kind == "metal_bars":
            for x in np.arange(0, w, ppf * 0.36):
                bar(0, px_h - 14, x, x + 5)
                bar(0, px_h - 14, x + 4, x + 5, 0.7)
        else:
            for y in np.linspace(0.2, 0.92, 5) * px_h:
                bar(y, y + 6, 0, w)
                bar(y + 4, y + 6, 0, w, 0.65)
        for x in posts:
            bar(0, px_h, x, x + 9)
            bar(0, px_h, x + 7, x + 9, 0.7)
        bar(0, 12, 0, w, 1.08)
        bar(10, 12, 0, w, 0.65)
        if kind == "metal_bars":
            bar(px_h - 18, px_h - 10, 0, w)
    return img


def swatch(kind: str, color: str, tile_w: float | None, tile_h: float | None, size: int = 256) -> np.ndarray:
    """Preview image for the catalogue, uint8 RGB."""
    if kind in ("glass", "metal_bars", "metal_rails"):
        sprite = railing_sprite(kind, color, 5.0, px_h=170)
        canvas = np.empty((size, size, 3), np.float32)
        canvas[:] = np.linspace(214, 188, size)[:, None, None] * np.array([0.96, 1.0, 1.02])
        canvas[214:] = np.array([170, 164, 154])
        sprite = cv2.resize(sprite, (size, 170), interpolation=cv2.INTER_AREA)
        a = sprite[..., 3:] / 255
        canvas[46:216] = canvas[46:216] * (1 - a) + sprite[..., :3] * a
        return np.clip(canvas, 0, 255).astype(np.uint8)
    tile = texture_tile(kind, color, tile_w or 2, tile_h or 1)
    span = 4 * PX_PER_FT
    return (
        cv2.resize(np.array(tile[:span, :span]), (size, size), interpolation=cv2.INTER_AREA)
        .clip(0, 255)
        .astype(np.uint8)
    )
