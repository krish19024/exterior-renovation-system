"""Runs the real pretrained models on a real photo. Skipped when the optional models are not downloaded."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from app.services import segmentation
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


def test_work_goes_on_while_the_models_look(client, project, monkeypatch):
    """A new name or a wall drawn during the search must not be lost."""
    pid = project["id"]
    box = [[100, 100], [200, 100], [200, 400], [100, 400]]

    def look(photo, rgb):
        client.put(f"/api/projects/{pid}", json={"name": "New name"})
        client.post(f"/api/projects/{pid}/regions", json={"regions": [{"type": "pillar", "polygon": box}]})
        window = [[x + 300, y] for x, y in box]
        return {"regions": [{"type": "window", "polygon": window, "confidence": 0.9}], "notes": []}

    monkeypatch.setattr(segmentation, "detect_regions", look)
    p = client.post(f"/api/projects/{pid}/regions/detect").json()
    assert p["name"] == "New name" and [r["type"] for r in p["regions"]] == ["pillar", "window"]


def test_sections_of_an_old_photo_are_not_put_on_a_new_one(client, project, jpg, monkeypatch):
    pid = project["id"]

    def look(photo, rgb):
        client.post(
            "/api/projects/upload", files={"file": ("new.jpg", jpg, "image/jpeg")}, data={"project_id": pid}
        ).raise_for_status()
        return {"regions": [{"type": "window", "polygon": [[9, 9], [90, 9], [90, 90]], "confidence": 0.9}], "notes": []}

    monkeypatch.setattr(segmentation, "detect_regions", look)
    r = client.post(f"/api/projects/{pid}/regions/detect")
    assert r.status_code == 409 and "changed" in r.json()["detail"]
    assert client.get(f"/api/projects/{pid}").json()["regions"] == []
