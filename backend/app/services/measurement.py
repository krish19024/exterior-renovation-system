"""Turns outlines on a photo into approximate real-world areas and lengths.

Scale comes from one of three places, in order of trust:
  1. a dimension the user marked on the photo (a line, or 4 corners of a flat rectangle)
  2. a standard door or window height, if the user marked one
  3. storeys x a standard storey height
2 and 3 are always labelled as assumptions. Per-region dimensions typed by the user override all of them.
"""

from dataclasses import dataclass, field

import cv2
import numpy as np

from app.services.masks import OPENINGS, Shape, build_masks
from app.utils.geometry import Polygon

METHOD_LABELS = {
    "user_measured": "User measured",
    "reference_estimate": "Reference-based estimate",
    "assumption_estimate": "Assumption-based estimate",
    "manual_correction": "Manual correction",
}


@dataclass
class Scale:
    """Maps photo pixels to feet with a 3x3 homography (a plain scale factor in the simple case)."""

    matrix: np.ndarray
    method: str
    note: str
    perspective: bool = False

    def to_feet(self, points: Polygon) -> np.ndarray:
        pts = np.asarray(points, np.float64).reshape(-1, 1, 2)
        return cv2.perspectiveTransform(pts, self.matrix).reshape(-1, 2)

    def area(self, mask: np.ndarray) -> float:
        """Sum of each pixel's true area. For a homography the local area factor is |det H| / |w|^3."""
        h = self.matrix
        det = abs(np.linalg.det(h))
        if not self.perspective:
            return float(np.count_nonzero(mask) * det / abs(h[2, 2]) ** 3)
        ys, xs = np.nonzero(mask)
        w = h[2, 0] * (xs + 0.5) + h[2, 1] * (ys + 0.5) + h[2, 2]
        return float(np.sum(det / np.abs(w) ** 3))

    def feet_per_pixel(self) -> float:
        return float(np.sqrt(abs(np.linalg.det(self.matrix)) / abs(self.matrix[2, 2]) ** 3))


def _linear(ft_per_px: float, method: str, note: str) -> Scale:
    return Scale(np.diag([ft_per_px, ft_per_px, 1.0]), method, note)


class CalibrationError(ValueError):
    pass


def _in_order(corners: np.ndarray) -> np.ndarray:
    """Top left, top right, bottom right, bottom left, whatever order they were clicked in."""
    d = corners - corners.mean(0)
    around = corners[np.argsort(np.arctan2(d[:, 1], d[:, 0]))]
    return np.roll(around, -int(np.argmin(around.sum(1))), axis=0)


def scale_from_calibration(cal: dict, width: int, height: int) -> Scale:
    known = cal.get("basis") == "known"
    method = "reference_estimate" if known else "assumption_estimate"
    label = cal.get("label") or "reference"
    if cal["mode"] == "line":
        (x1, y1), (x2, y2) = cal["points"]
        px = float(np.hypot(x2 - x1, y2 - y1))
        if px < 10:
            raise CalibrationError("The reference line is too short. Mark a longer edge.")
        ft = cal["length_ft"]
        origin = "your measurement" if known else "a standard size, not measured"
        return _linear(ft / px, method, f"{label}: {ft:g} ft across {px:.0f} px ({origin})")

    corners = _in_order(np.asarray(cal["points"], np.float32))
    if not cv2.isContourConvex(corners.reshape(-1, 1, 2)) or cv2.contourArea(corners) < 400:
        raise CalibrationError("Mark the 4 separate corners of a flat rectangle.")
    w_ft, h_ft = cal["width_ft"], cal["height_ft"]
    target = np.array([[0, 0], [w_ft, 0], [w_ft, h_ft], [0, h_ft]], np.float32)
    matrix = cv2.getPerspectiveTransform(corners, target).astype(np.float64)
    # Beyond the vanishing line the mapping flips and areas explode, so refuse steep views
    img = np.array([[0, 0, 1], [width, 0, 1], [width, height, 1], [0, height, 1]], float)
    w = img @ matrix[2]
    inside = corners.mean(0)
    w0 = float(matrix[2] @ np.array([inside[0], inside[1], 1.0]))
    if np.min(w / w0) < 0.15:
        raise CalibrationError(
            "This angle is too steep to correct reliably. Use a straighter photo or a single reference line."
        )
    return Scale(matrix, method, f"{label}: {w_ft:g} x {h_ft:g} ft rectangle, perspective corrected", True)


def assumed_scale(shapes: list[Shape], storeys: int, height: int, defaults: dict[str, float]) -> Scale:
    def tallest(kind: str) -> float:
        hs = [np.ptp(np.asarray(s.polygon)[:, 1]) for s in shapes if s.type == kind]
        return float(max(hs)) if hs else 0.0

    if (px := tallest("door")) >= 10:
        ft = defaults["door"]
        return _linear(ft / px, "assumption_estimate", f"Assumed: tallest door is {ft:g} ft high")
    if (px := tallest("window")) >= 10:
        ft = defaults["window"]
        return _linear(ft / px, "assumption_estimate", f"Assumed: tallest window is {ft:g} ft high")
    ys = np.concatenate([np.asarray(s.polygon)[:, 1] for s in shapes]) if shapes else np.array([0, height])
    ft = defaults["storey"] * max(storeys, 1)
    return _linear(
        ft / max(float(np.ptp(ys)), 1.0),
        "assumption_estimate",
        f"Assumed: {storeys} storey(s) of {defaults['storey']:g} ft = {ft:g} ft total height",
    )


@dataclass
class MeasureInput:
    shape: Shape
    code: str = ""
    name: str = ""
    manual: dict = field(default_factory=dict)
    confirmed: bool = False


def _oriented_size(ft: np.ndarray) -> tuple[float, float]:
    """(width, height) of the tightest rotated box; width is the side closer to horizontal."""
    box = cv2.boxPoints(cv2.minAreaRect(ft.astype(np.float32)))
    a, b = box[1] - box[0], box[2] - box[1]
    la, lb = float(np.hypot(*a)), float(np.hypot(*b))
    a_is_width = abs(a[0]) * lb >= abs(b[0]) * la
    return (la, lb) if a_is_width else (lb, la)


def _box(polygon: Polygon) -> tuple[slice, slice]:
    """Rows and columns of a mask that the outline can touch. Counting only there keeps large photos fast."""
    p = np.asarray(polygon)
    (x0, y0), (x1, y1) = np.maximum(np.floor(p.min(0)).astype(int) - 1, 0), np.ceil(p.max(0)).astype(int) + 2
    return slice(y0, y1), slice(x0, x1)


def pillar_perimeter(width: float, depth: float, sides: int) -> float:
    """Exposed perimeter. 4 sides is free-standing; 3 and 2 are built against a wall or corner."""
    return {1: width, 2: width + depth, 3: width + 2 * depth, 4: 2 * (width + depth)}[sides]


def measure_regions(inputs: list[MeasureInput], scale: Scale, width: int, height: int) -> list[dict]:
    masks = build_masks([i.shape for i in inputs], width, height)
    sizes: dict[str, tuple[float, float]] = {}
    front: dict[str, float] = {}  # real front-face area of the pixels each region owns
    stretch: dict[str, float | None] = {}  # typed size / photo size, or None for a full width x height rectangle

    boxes = {i.shape.id: _box(i.shape.polygon) for i in inputs}
    pixels = {k: np.count_nonzero(mask[boxes[k]]) for k, mask in masks.owned.items()}

    for i in inputs:
        sid, m = i.shape.id, i.manual
        ft = scale.to_feet(i.shape.polygon)
        if i.shape.type in ("pillar", "railing"):
            w, h = _oriented_size(ft)
        else:
            w, h = float(np.ptp(ft[:, 0])), float(np.ptp(ft[:, 1]))
        photo_size = w * h
        w, h = m.get("width_ft") or w, m.get("height_ft") or h
        sizes[sid] = (w, h)
        # With one typed side the outline keeps its shape and is stretched; two typed sides describe a rectangle
        both = bool(m.get("width_ft") and m.get("height_ft"))
        stretch[sid] = None if both else (w * h / photo_size if photo_size else 1.0)
        full_px = np.count_nonzero(masks.full[sid][boxes[sid]])
        owned_share = pixels[sid] / full_px if full_px else 0
        if m.get("area_ft") and i.shape.type != "pillar":
            front[sid] = m["area_ft"]
        elif stretch[sid] is None:
            front[sid] = w * h * owned_share
        else:
            front[sid] = scale.area(masks.owned[sid]) * stretch[sid]

    results = []
    for i in inputs:
        s, m = i.shape, i.manual
        w, h = sizes[s.id]
        has_dims = bool(m.get("width_ft") or m.get("height_ft"))
        overridden = has_dims or bool(m.get("area_ft") or m.get("length_ft"))
        if overridden:
            method = "user_measured" if m.get("on_site") else "manual_correction"
            note = "Dimensions typed by you" + (" from an on-site measurement" if m.get("on_site") else "")
        else:
            method, note = scale.method, scale.note

        openings = overlaps = sides_area = 0.0
        length = None
        depth = m.get("depth_ft")
        exposed = None

        if s.type == "railing":
            length = m.get("length_ft") or (w + 2 * (depth or 0))
            gross = net = w * h
        elif s.type == "pillar":
            exposed = int(m.get("exposed_sides") or 3)
            if not depth:
                depth = w
                note += "; depth assumed equal to width"
            if not m.get("exposed_sides"):
                note += "; 3 exposed sides assumed"
            gross = net = pillar_perimeter(w, depth, exposed) * h
            if m.get("area_ft"):
                gross = net = m["area_ft"]
        elif m.get("area_ft"):
            gross = net = m["area_ft"]
        else:
            k = stretch[s.id]
            gross = w * h if k is None else scale.area(masks.full[s.id]) * k
            if s.type not in OPENINGS:
                for j in inputs:
                    o = j.shape
                    if o.id == s.id or o.type == "railing":
                        continue
                    box = boxes[o.id]
                    shared = np.count_nonzero(masks.owned[o.id][box] & masks.full[s.id][box])
                    if not shared:
                        continue
                    share = front[o.id] * shared / pixels[o.id]
                    if o.type in OPENINGS:
                        openings += share
                    else:
                        overlaps += share
            if depth and s.type in ("balcony", "parapet"):
                sides_area = 2 * depth * h
            net = max(gross - openings - overlaps, 0) + sides_area

        results.append(
            {
                "region_id": s.id,
                "code": i.code,
                "name": i.name,
                "type": s.type,
                "width_ft": round(w, 2),
                "height_ft": round(h, 2),
                "depth_ft": round(depth, 2) if depth else None,
                "exposed_sides": exposed,
                "gross_area": round(gross, 2),
                "openings_area": round(openings, 2),
                "overlap_area": round(overlaps, 2),
                "side_area": round(sides_area, 2),
                "net_area": round(net, 2),
                "length_ft": round(length, 2) if length is not None else None,
                "unit": "running ft" if s.type == "railing" else "sq ft",
                "method": method,
                "method_label": METHOD_LABELS[method],
                "note": note,
                "manual": m,
                "confirmed": i.confirmed,
            }
        )
    return results


def summarise(results: list[dict]) -> dict:
    def area(*types: str) -> float:
        return round(sum(r["net_area"] for r in results if r["type"] in types), 2)

    return {
        "wall_area": area("main_wall"),
        "balcony_area": area("balcony"),
        "pillar_area": area("pillar"),
        "parapet_area": area("parapet"),
        "gate_area": area("gate"),
        "roof_edge_area": area("roof_edge"),
        "openings_area": area("window", "door"),
        "railing_length": round(sum(r["length_ft"] or 0 for r in results), 2),
        "total_surface_area": area("main_wall", "balcony", "pillar", "parapet", "gate", "roof_edge"),
    }
