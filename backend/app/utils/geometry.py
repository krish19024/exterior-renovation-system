"""Polygon helpers. All coordinates are pixels of the working image."""

import math

import cv2
import numpy as np

Polygon = list[list[float]]
MIN_AREA_PX = 64


class InvalidPolygon(ValueError):
    pass


def polygon_area(points: Polygon) -> float:
    p = np.asarray(points, float)
    x, y = p[:, 0], p[:, 1]
    return float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2)


def _cross(o, a, b) -> float:
    return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])


def is_simple(points: Polygon) -> bool:
    """True when no two non-adjacent edges cross."""
    n = len(points)
    for i in range(n):
        a, b = points[i], points[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            c, d = points[j], points[(j + 1) % n]
            if _cross(a, b, c) * _cross(a, b, d) < 0 and _cross(c, d, a) * _cross(c, d, b) < 0:
                return False
    return True


def clean_polygon(points: Polygon, width: int, height: int) -> Polygon:
    """Validate a polygon and clamp it to the image. Raises InvalidPolygon with a user-facing message."""
    if len(points) > 400:
        raise InvalidPolygon("This outline has too many points. Use 400 or fewer.")
    out: Polygon = []
    for pt in points:
        if len(pt) != 2 or not all(math.isfinite(v) for v in pt):
            raise InvalidPolygon("Every outline point needs a valid x and y position.")
        x = round(min(max(float(pt[0]), 0), width), 1)
        y = round(min(max(float(pt[1]), 0), height), 1)
        if not out or [x, y] != out[-1]:
            out.append([x, y])
    if len(out) > 1 and out[0] == out[-1]:
        out.pop()
    if len(out) < 3:
        raise InvalidPolygon("An outline needs at least 3 different points.")
    # Before the size check, because the two halves of a crossed outline can cancel out to no area
    if not is_simple(out):
        raise InvalidPolygon("The outline crosses over itself. Place the points in order around the edge.")
    if polygon_area(out) < MIN_AREA_PX:
        raise InvalidPolygon("This outline is too small. Draw around a larger part of the house.")
    return out


def polygon_mask(points: Polygon, width: int, height: int) -> np.ndarray:
    mask = np.zeros((height, width), np.uint8)
    cv2.fillPoly(mask, [np.round(np.asarray(points, float)).astype(np.int32)], 255)
    return mask


def mask_to_polygon(mask: np.ndarray, detail: float = 0.004) -> Polygon | None:
    """Largest outline in a mask, simplified until it does not cross itself."""
    contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    contour = max(contours, key=cv2.contourArea)
    perimeter = cv2.arcLength(contour, True)
    for step in range(8):
        approx = cv2.approxPolyDP(contour, detail * (1.4**step) * perimeter, True).reshape(-1, 2)
        pts = [[float(x), float(y)] for x, y in approx]
        if len(pts) < 3 or polygon_area(pts) < MIN_AREA_PX:
            return None
        if len(pts) <= 120 and is_simple(pts):
            return pts
    return None


def fit_quad(points: Polygon) -> np.ndarray | None:
    """Fit a 4-corner outline (top-left, top-right, bottom-right, bottom-left) if the shape is close to one.

    Used to lay textures in perspective along a wall instead of flat against the photo.
    """
    pts = np.asarray(points, np.float32).reshape(-1, 1, 2)
    hull = cv2.convexHull(pts)
    if len(hull) < 4:
        return None
    perimeter = cv2.arcLength(hull, True)
    quad = None
    for eps in np.linspace(0.005, 0.12, 24):
        approx = cv2.approxPolyDP(hull, eps * perimeter, True)
        if len(approx) == 4:
            quad = approx.reshape(4, 2).astype(np.float32)
            break
        if len(approx) < 4:
            return None
    if quad is None or not 0.85 <= polygon_area(points) / max(cv2.contourArea(quad), 1) <= 1.18:
        return None
    by_y = quad[np.argsort(quad[:, 1])]
    top, bottom = by_y[:2], by_y[2:]
    top, bottom = top[np.argsort(top[:, 0])], bottom[np.argsort(bottom[:, 0])]
    ordered = np.array([top[0], top[1], bottom[1], bottom[0]], np.float32)
    if not cv2.isContourConvex(ordered.reshape(-1, 1, 2)):
        return None
    return ordered
