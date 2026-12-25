"""AI-assisted region identification.

detect_regions()  whole photo -> suggested regions
  1. scene model   finds the building outline (and rejects sky, trees, vehicles)
  2. word detector finds what it is asked for in words ("window", "door") inside that outline (OWL-ViT)
  3. SlimSAM       tightens each suggestion to the real edges, but only when it agrees with step 2
  Without the word detector, a smaller model trained on street fronts does step 2.
segment_at()      one click -> one outline (SlimSAM)

Everything returned is a suggestion with a confidence value. The user reviews, corrects and confirms.
"""

import threading
from collections import OrderedDict

import cv2
import numpy as np

from app.services.ai_models import ModelUnavailable, session
from app.utils.geometry import Polygon, mask_to_polygon

_MEAN = np.array([0.485, 0.456, 0.406], np.float32)
_STD = np.array([0.229, 0.224, 0.225], np.float32)

# ADE20K classes that make up a house: wall, building, window, house, railing, column, skyscraper, door,
# screen door, awning, bannister
_BUILDING = [0, 1, 8, 25, 38, 42, 48, 14, 58, 86, 95]
_SKY = 2
# CMP Facade classes -> our region types
_FACADE = {"window": [3, 8], "door": [4], "balcony": [7], "pillar": [11]}
# OWL-ViT is asked for "a photo of a <word>". The numbers are the words in its own vocabulary, so the app needs no
# tokenizer for it. Only windows and doors are suggested: the other words keep a railing from passing for a window
_PROMPT, _PROMPT_END = [49406, 320, 1125, 539, 320], [49407]
_WORDS = {"window": [4879], "door": [2489], "railing": [559, 3299], "pillar": [17322], "balcony": [16169]}
_WORD_SCORE = 0.15
_CLIP_MEAN = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
_CLIP_STD = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)
MIN_BUILDING_SHARE = 0.08


def _logits(name: str, rgb: np.ndarray, size: tuple[int, int]) -> np.ndarray:
    s = session(name)
    x = (cv2.resize(rgb, (512, 512), interpolation=cv2.INTER_AREA).astype(np.float32) / 255 - _MEAN) / _STD
    out = s.run(None, {s.first_input: x.transpose(2, 0, 1)[None]})[0][0]
    out = np.exp(out - out.max(0, keepdims=True))
    out /= out.sum(0, keepdims=True)
    return out if size == out.shape[1:] else np.stack([cv2.resize(c, size[::-1]) for c in out])


def _keep_large(mask: np.ndarray, share: float) -> np.ndarray:
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype(np.uint8), connectivity=8)
    if n <= 1:
        return mask.astype(bool)
    sizes = stats[1:, cv2.CC_STAT_AREA]
    keep = [i + 1 for i, a in enumerate(sizes) if a >= share * sizes.max()]
    return np.isin(labels, keep)


def building_mask(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, float]:
    """(building, sky, confidence) at working resolution."""
    h, w = rgb.shape[:2]
    small = (max(h // 2, 1), max(w // 2, 1))
    p = _logits("scene", rgb, (128, 128))
    house = cv2.resize(p[_BUILDING].sum(0), small[::-1])
    sky = cv2.resize(p[_SKY], small[::-1])
    mask = _keep_large(house > 0.5, 0.12)
    mask = cv2.morphologyEx(mask.astype(np.uint8), cv2.MORPH_OPEN, np.ones((5, 5), np.uint8)) > 0
    confidence = float(house[mask].mean()) if mask.any() else 0.0
    up = lambda m: cv2.resize(m.astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST) > 0  # noqa: E731
    return up(mask), up(sky > 0.5), confidence


def building_share(rgb: np.ndarray) -> float | None:
    """Fraction of the photo that looks like a building, or None when the model is unavailable."""
    try:
        return float(building_mask(rgb)[0].mean())
    except ModelUnavailable:
        return None


# --- SlimSAM -------------------------------------------------------------------------------------------------

_embeddings: OrderedDict[str, tuple] = OrderedDict()
_embed_lock = threading.Lock()


def _embedding(key: str, rgb: np.ndarray):
    with _embed_lock:
        if key in _embeddings:
            _embeddings.move_to_end(key)
            return _embeddings[key]
    s = session("sam_encoder")
    h, w = rgb.shape[:2]
    scale = 1024 / max(h, w)
    nh, nw = round(h * scale), round(w * scale)
    img = cv2.resize(rgb, (nw, nh), interpolation=cv2.INTER_LINEAR).astype(np.float32) / 255
    x = np.zeros((1, 3, 1024, 1024), np.float32)
    x[0, :, :nh, :nw] = ((img - _MEAN) / _STD).transpose(2, 0, 1)
    embedding, positional = s.run(["image_embeddings", "image_positional_embeddings"], {"pixel_values": x})
    value = (embedding, positional, scale, nh, nw)
    with _embed_lock:
        _embeddings[key] = value
        while len(_embeddings) > 8:
            _embeddings.popitem(last=False)
    return value


def _sam_masks(key: str, rgb: np.ndarray, points: list[list[float]], labels: list[int]):
    """All candidate masks (whole / part / sub-part) with the model's own quality score."""
    embedding, positional, scale, nh, nw = _embedding(key, rgb)
    decoder = session("sam_decoder")
    masks, scores = [], []
    out = decoder.run(
        ["pred_masks", "iou_scores"],
        {
            "input_points": (np.array(points, np.float32) * scale)[None, None],
            "input_labels": np.array(labels, np.int64)[None, None],
            "image_embeddings": embedding,
            "image_positional_embeddings": positional,
        },
    )
    h, w = rgb.shape[:2]
    for m, score in zip(out[0][0, 0], out[1][0, 0], strict=True):
        full = cv2.resize(m, (1024, 1024), interpolation=cv2.INTER_LINEAR)[:nh, :nw]
        masks.append(cv2.resize(full, (w, h), interpolation=cv2.INTER_LINEAR) > 0)
        scores.append(float(score))
    return masks, scores


def _component_at(mask: np.ndarray, x: float, y: float) -> np.ndarray:
    """Keep only the connected piece under the click."""
    _, labels = cv2.connectedComponents(mask.astype(np.uint8))
    hit = labels[min(int(y), mask.shape[0] - 1), min(int(x), mask.shape[1] - 1)]
    return labels == hit if hit else _keep_large(mask, 1.0)


def segment_at(key: str, rgb: np.ndarray, points: list[list[float]], labels: list[int]) -> dict | None:
    masks, scores = _sam_masks(key, rgb, points, labels)
    first = next((p for p, lab in zip(points, labels, strict=True) if lab == 1), points[0])
    order = sorted(range(len(masks)), key=lambda i: -scores[i])
    kernel = np.ones((3, 3), np.uint8)
    for i in order:
        clean = cv2.morphologyEx(masks[i].astype(np.uint8), cv2.MORPH_OPEN, kernel)
        polygon = mask_to_polygon(_component_at(clean > 0, *first))
        if polygon:
            return {"polygon": polygon, "confidence": round(min(scores[i], 1.0), 2)}
    return None


# --- Whole-photo detection -----------------------------------------------------------------------------------


def _refine(key: str, rgb: np.ndarray, rough: np.ndarray) -> np.ndarray:
    """Snap a rough component to image edges, but only if SlimSAM broadly agrees with it."""
    dist = cv2.distanceTransform(rough.astype(np.uint8), cv2.DIST_L2, 5)
    y, x = np.unravel_index(int(dist.argmax()), dist.shape)
    try:
        masks, _ = _sam_masks(key, rgb, [[float(x), float(y)]], [1])
    except ModelUnavailable:
        return rough
    best, best_iou = rough, 0.5
    for m in masks:
        iou = (m & rough).sum() / max((m | rough).sum(), 1)
        if iou > best_iou:
            best, best_iou = m, iou
    return best


def _squared_off(mask: np.ndarray) -> np.ndarray | None:
    """Windows and doors are convex. Fill small bites; drop ragged shapes that are really shadows."""
    contours, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    contour = max(contours, key=cv2.contourArea)
    hull = cv2.convexHull(contour)
    if cv2.contourArea(contour) < 0.72 * max(cv2.contourArea(hull), 1):
        return None
    out = np.zeros(mask.shape, np.uint8)
    cv2.fillPoly(out, [hull], 1)
    return out > 0


def _roof_edge(building: np.ndarray, sky: np.ndarray) -> Polygon | None:
    """A thin band along the top of the building where it meets the sky."""
    columns = np.nonzero(building.any(0))[0]
    if len(columns) < 40:
        return None
    tops = building.argmax(0)[columns].astype(np.float32)
    above = np.clip(tops.astype(int) - 8, 0, None)
    if sky[above, columns].mean() < 0.35:
        return None
    height = np.ptp(np.nonzero(building.any(1))[0])
    band = max(height * 0.025, 6)
    line = np.stack([columns, tops], 1).astype(np.float32).reshape(-1, 1, 2)
    line = cv2.approxPolyDP(line, height * 0.012, False).reshape(-1, 2)
    if len(line) < 2:
        return None
    lower = line[::-1] + np.array([0, band])
    band_mask = np.zeros(building.shape, np.uint8)
    cv2.fillPoly(band_mask, [np.round(np.vstack([line, lower])).astype(np.int32)], 1)
    return mask_to_polygon(band_mask, 0.002)


Found = tuple[int, dict, np.ndarray]  # size, {type, confidence}, rough mask


def _overlap(a: np.ndarray, b: np.ndarray) -> float:
    """How much of the smaller box lies in the other one."""
    x1, y1 = np.maximum(a[:2], b[:2])
    x2, y2 = np.minimum(a[2:], b[2:])
    smaller = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
    return max(x2 - x1, 0) * max(y2 - y1, 0) / max(smaller, 1)


def _looks(building: np.ndarray) -> list[tuple[int, int, int, int]]:
    """The building with a small margin, then its two halves with some overlap, so small windows are seen larger."""
    h, w = building.shape
    ys, xs = np.nonzero(building)
    mx, my = 0.04 * np.ptp(xs), 0.04 * np.ptp(ys)
    x1, y1 = max(int(xs.min() - mx), 0), max(int(ys.min() - my), 0)
    x2, y2 = min(int(xs.max() + mx) + 1, w), min(int(ys.max() + my) + 1, h)
    if x2 - x1 >= y2 - y1:
        part = int(0.6 * (x2 - x1))
        return [(x1, y1, x2, y2), (x1, y1, x1 + part, y2), (x2 - part, y1, x2, y2)]
    part = int(0.6 * (y2 - y1))
    return [(x1, y1, x2, y2), (x1, y1, x2, y1 + part), (x1, y2 - part, x2, y2)]


def _by_words(rgb: np.ndarray, building: np.ndarray) -> list[Found]:
    """OWL-ViT: find what the words name."""
    model = session("words")
    h, w = rgb.shape[:2]
    names = list(_WORDS)
    ids, real = np.zeros((len(names), 16), np.int64), np.zeros((len(names), 16), np.int64)
    for row, word in enumerate(_WORDS.values()):
        prompt = _PROMPT + word + _PROMPT_END
        ids[row, : len(prompt)], real[row, : len(prompt)] = prompt, 1

    boxes: list[tuple[float, str, np.ndarray]] = []
    for x1, y1, x2, y2 in _looks(building):
        view = cv2.resize(rgb[y1:y2, x1:x2], (768, 768), interpolation=cv2.INTER_AREA).astype(np.float32) / 255
        logits, found = model.run(
            ["logits", "pred_boxes"],
            {
                "pixel_values": ((view - _CLIP_MEAN) / _CLIP_STD).transpose(2, 0, 1)[None],
                "input_ids": ids,
                "attention_mask": real,
            },
        )
        scores = 1 / (1 + np.exp(-logits[0]))
        best = scores.argmax(1)
        for i in np.flatnonzero(scores.max(1) >= _WORD_SCORE):
            if names[best[i]] not in ("window", "door"):
                continue
            cx, cy, bw, bh = found[0][i] * [x2 - x1, y2 - y1, x2 - x1, y2 - y1]
            box = np.array([x1 + cx - bw / 2, y1 + cy - bh / 2, x1 + cx + bw / 2, y1 + cy + bh / 2])
            if bw * bh <= 0.25 * h * w:  # a quarter of the photo is a house front, not a window
                boxes.append((float(scores[i].max()), names[best[i]], np.clip(box, 0, [w, h, w, h])))

    kept: list[tuple[float, str, np.ndarray]] = []
    for box in sorted(boxes, key=lambda b: -b[0]):  # one opening gives several boxes: keep the surest
        if not any(_overlap(k[2], box[2]) > 0.6 for k in kept):
            kept.append(box)
    out = []
    for score, word, box in kept:
        x1, y1, x2, y2 = np.round(box).astype(int)
        mask = np.zeros((h, w), bool)
        mask[y1:y2, x1:x2] = True
        out.append((int(mask.sum()), {"type": word, "confidence": round(score, 2)}, mask))
    return out


def _by_facade_model(facade: np.ndarray, near: np.ndarray, area: int) -> list[Found]:
    h, w = near.shape
    classes = facade.argmax(0)
    out = []
    for kind, ids in _FACADE.items():
        prob = facade[ids].sum(0)
        m = np.isin(classes, ids).astype(np.uint8)
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, np.ones((7, 7), np.uint8))
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
        n, labels, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=4)
        for i in range(1, n):
            if stats[i, cv2.CC_STAT_AREA] * 4 < 0.0022 * area:
                continue
            comp = cv2.resize((labels == i).astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST) > 0
            confidence = round(float(prob[labels == i].mean()), 2)
            out.append((int(comp.sum()), {"type": kind, "confidence": confidence}, comp))
    return out


def detect_regions(key: str, rgb: np.ndarray) -> dict:
    h, w = rgb.shape[:2]
    notes: list[str] = []
    try:
        building, sky, house_conf = building_mask(rgb)
    except ModelUnavailable:
        notes.append("The building-outline model is not available, so the wall outline is rough.")
        rough = _logits("facade", rgb, (h // 2, w // 2))[[2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]].sum(0) > 0.6
        building = cv2.resize(_keep_large(rough, 0.5).astype(np.uint8), (w, h), interpolation=cv2.INTER_NEAREST) > 0
        sky, house_conf = np.zeros((h, w), bool), 0.4

    if building.mean() < MIN_BUILDING_SHARE:
        return {
            "regions": [],
            "notes": ["No building structure could be identified confidently. Draw the regions by hand."],
        }

    regions: list[dict] = []
    outline = mask_to_polygon(building, 0.0035)
    if outline:
        regions.append({"type": "main_wall", "polygon": outline, "confidence": round(house_conf, 2)})

    near = cv2.dilate(building.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    try:
        found = _by_words(rgb, building)
    except ModelUnavailable:
        found = _by_facade_model(_logits("facade", rgb, (h // 2, w // 2)), near, int(building.sum()))
    found = [f for f in found if (f[2] & near).sum() >= 0.7 * f[0]]
    found.sort(key=lambda f: -f[0])
    used = np.zeros((h, w), bool)
    for _, region, comp in found[:30]:
        mask = _refine(key, rgb, comp)
        if (mask & used).sum() > 0.4 * mask.sum():
            continue
        if region["type"] in ("window", "door"):
            mask = _squared_off(mask)
            if mask is None:
                continue
        polygon = mask_to_polygon(mask, 0.012)
        if polygon:
            used |= mask
            regions.append({**region, "polygon": polygon})

    if roof := _roof_edge(building, sky):
        regions.append({"type": "roof_edge", "polygon": roof, "confidence": 0.4})
        notes.append("The roof edge is placed along the skyline by geometry, not recognised. Check it.")
    notes.append(
        "Parapets, gates and railings are not detected automatically. Add them with the magic-select or draw tool."
    )
    return {"regions": regions, "notes": notes}
