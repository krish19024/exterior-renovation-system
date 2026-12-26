"""Decides which region owns each pixel, so no surface is painted or counted twice."""

from dataclasses import dataclass

import numpy as np

from app.utils.geometry import Polygon, polygon_mask

REGION_TYPES = {
    "main_wall": "Main wall",
    "balcony": "Balcony",
    "pillar": "Pillar / column",
    "parapet": "Parapet wall",
    "gate": "Gate area",
    "roof_edge": "Roof edge",
    "railing": "Railing",
    "window": "Window",
    "door": "Door",
}
OPENINGS = {"window", "door"}

# Lower number is in front. Railings are see-through: they are drawn on top of everything but do not
# remove the wall behind them, so they are handled separately.
_PRIORITY = {
    "pillar": 0,
    "window": 1,
    "door": 1,
    "roof_edge": 2,
    "parapet": 3,
    "balcony": 4,
    "gate": 5,
    "main_wall": 6,
}


@dataclass
class Shape:
    id: str
    type: str
    polygon: Polygon


@dataclass
class RegionMasks:
    full: dict[str, np.ndarray]  # everything inside the outline
    owned: dict[str, np.ndarray]  # only the pixels this region owns


def build_masks(shapes: list[Shape], width: int, height: int) -> RegionMasks:
    full = {s.id: polygon_mask(s.polygon, width, height) > 0 for s in shapes}
    owned: dict[str, np.ndarray] = {}
    taken = np.zeros((height, width), bool)
    solid = [s for s in shapes if s.type != "railing"]
    size = {s.id: np.count_nonzero(full[s.id]) for s in solid}
    # Within one layer the smaller, more specific outline wins
    for s in sorted(solid, key=lambda s: (_PRIORITY[s.type], size[s.id], s.id)):
        owned[s.id] = full[s.id] & ~taken
        taken |= full[s.id]
    for s in shapes:
        if s.type == "railing":
            owned[s.id] = full[s.id]
    return RegionMasks(full, owned)
