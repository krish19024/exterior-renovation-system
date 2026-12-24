"""Runs the real pretrained models on a real photo. Skipped when the optional models are not downloaded."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from app.services.ai_models import MODELS
from app.services.segmentation import detect_regions, segment_at
from app.utils.geometry import clean_polygon, polygon_mask

SAMPLE = Path(__file__).parents[2] / "sample_data" / "house_gujarat_parapet.jpg"
pytestmark = pytest.mark.skipif(
    not all(m.path.exists() for m in MODELS.values()), reason="run: python -m app.scripts.download_models"
)


@pytest.fixture(scope="module")
def photo():
    img = Image.open(SAMPLE).convert("RGB")
    img.thumbnail((1200, 1200))
    return np.asarray(img)


def test_detects_wall_and_openings(photo):
    h, w = photo.shape[:2]
    found = detect_regions("sample", photo)["regions"]
    kinds = [r["type"] for r in found]
    assert kinds.count("main_wall") == 1 and kinds.count("window") >= 2
    for r in found:
        clean_polygon(r["polygon"], w, h)
        assert 0 <= r["confidence"] <= 1
    wall = polygon_mask(next(r for r in found if r["type"] == "main_wall")["polygon"], w, h) > 0
    assert 0.4 < wall.mean() < 0.95 and not wall[5, 5]


def test_click_selects_pillar(photo):
    h, w = photo.shape[:2]
    r = segment_at("sample", photo, [[w * 0.46, h * 0.6]], [1])
    xs, ys = np.array(r["polygon"]).T
    assert np.ptp(xs) < 0.12 * w and np.ptp(ys) > 0.4 * h


def test_no_building_gives_no_regions():
    noise = np.random.default_rng(0).integers(90, 140, (600, 800, 3)).astype(np.uint8)
    result = detect_regions("noise", noise)
    assert result["regions"] == [] and "No building structure" in result["notes"][0]
