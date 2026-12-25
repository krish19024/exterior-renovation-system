"""The sample house and the depth map behind the 3D view."""

import io
import json

import numpy as np
import pytest
from PIL import Image

from app.config import get_settings
from app.scripts.build_sample import FRONTEND, render, story
from app.services import depth, images, sample
from app.services.ai_models import MODELS


def test_opens_finished_and_only_once(client):
    first = client.post("/api/projects/sample").json()
    assert first["status"] == "report" and len(first["regions"]) == 17
    assert [(d["name"], d["grand_total"], d["stale"]) for d in first["designs"]] == [
        ("Design 1", 76778.65, False),
        ("Design 2", 94574.96, False),
    ]
    assert client.get(first["designs"][0]["image_url"]).status_code == 200
    assert client.post("/api/projects/sample").json()["id"] == first["id"]
    assert len(client.get("/api/projects").json()) == 1


@pytest.mark.parametrize("n", [0, 1])
def test_bundled_picture_is_what_the_renderer_makes(n):
    """Fails when the renderer changes: run python -m app.scripts.build_sample again."""
    design = sample.data()["designs"][n]
    now = render(images.load_rgb(sample.FOLDER / "house.jpg"), design).astype(int)
    bundled = np.asarray(Image.open(sample.FOLDER / design["picture"]).convert("RGB")).astype(int)
    assert np.abs(now - bundled).mean() < 2.5  # JPEG compression only


@pytest.mark.skipif(not (FRONTEND / "src").exists(), reason="the front end is not here")
def test_first_page_tells_the_numbers_of_this_house():
    """Fails when rates or sums change: run python -m app.scripts.build_sample again."""
    shown = json.loads((FRONTEND / "src" / "data" / "story.json").read_text(encoding="utf-8"))
    assert shown == json.loads(json.dumps(story())) and shown["total"] == 76778.65


def test_worked_example_in_how_it_works_is_the_pillar_of_this_house(client):
    p = client.post("/api/projects/sample").json()
    estimate = client.post(f"/api/projects/{p['id']}/estimation", json={"design_id": p["designs"][0]["id"]}).json()
    pillar = next(x for x in estimate["lines"] if x["region_name"] == "Corner pillar")
    assert (pillar["measure"], pillar["quantity"]["final"]) == (80.47, 88.52)
    assert (pillar["material_cost"], pillar["labour_cost"], pillar["total_cost"]) == (15933.6, 4023.5, 19957.1)


def test_depth_is_kept_with_the_project_and_removed_with_it(client):
    p = client.post("/api/projects/sample").json()
    r = client.get(f"/api/projects/{p['id']}/depth")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    rgb = np.asarray(Image.open(io.BytesIO(r.content)).convert("RGB")).astype(int)
    near = (rgb[..., 0] * 256 + rgb[..., 1]) / 65535
    h, w = near.shape
    assert near[-h // 10 :].mean() > near[: h // 10, : w // 5].mean() + 0.3  # the road is nearer than the sky
    assert list(get_settings().generated_dir.glob(f"depth_{p['id']}*"))
    client.delete(f"/api/projects/{p['id']}")
    assert not list(get_settings().generated_dir.glob(f"depth_{p['id']}*"))


def test_marked_walls_become_flat_and_corners_stay():
    y, x = np.mgrid[0:200, 0:300] / 300
    noise = np.random.default_rng(4).normal(0, 0.01, x.shape)
    wall = 0.3 + 0.4 * x + 0.1 * y
    corner = 0.4 + np.abs(x - 0.5)
    box = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
    middle = (slice(30, 170), slice(40, 260))

    flat = depth.flatten((wall + noise).astype(np.float32), [("main_wall", box)])
    assert np.abs(flat[middle] - wall[middle]).max() < 0.004
    folded = depth.flatten((corner + noise).astype(np.float32), [("main_wall", box)])
    assert np.abs(folded[middle] - corner[middle]).max() < 0.05


def test_railing_is_as_near_as_its_bars():
    near = np.full((120, 300), 0.1, np.float32)
    near[:, ::4] = near[:, 1::4] = near[:, 2::4] = 0.6
    box = [[0.1, 0.1], [0.9, 0.1], [0.9, 0.9], [0.1, 0.9]]
    assert np.abs(depth.flatten(near, [("railing", box)])[20:100, 40:260] - 0.6).max() < 0.01


def test_depth_survives_the_picture_format():
    near = np.random.default_rng(5).random((40, 60)).astype(np.float32)
    assert np.abs(depth.decode(depth.encode(near)) - near).max() < 1e-4


@pytest.mark.skipif(not MODELS["depth"].path.exists(), reason="depth model not downloaded")
def test_depth_model_runs_on_any_shape():
    photo = np.random.default_rng(2).integers(0, 255, (300, 500, 3), np.uint8)
    out = depth.estimate(photo)
    assert out.shape[0] < out.shape[1] and 0 <= out.min() and out.max() <= 1


def test_depth_says_so_when_models_are_off(client, project, monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_segmentation_enabled", False)
    r = client.get(f"/api/projects/{project['id']}/depth")
    assert r.status_code == 503 and "not available" in r.json()["detail"]
