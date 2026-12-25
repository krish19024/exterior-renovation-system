import os
import tempfile

# Point the app at throwaway storage before anything imports it
_tmp = tempfile.mkdtemp(prefix="facade-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["STORAGE_DIR"] = _tmp
os.environ["IMAGE_PROVIDER"] = "none"

import io  # noqa: E402

import numpy as np  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

from app.main import app  # noqa: E402
from app.services.limits import limiter  # noqa: E402


def house_image(size=(1200, 900)) -> Image.Image:
    """A simple drawn facade with grain, so focus and contrast checks pass."""
    img = Image.new("RGB", size, (150, 190, 225))
    d = ImageDraw.Draw(img)
    w, h = size
    d.rectangle([w * 0.1, h * 0.2, w * 0.9, h * 0.9], fill=(205, 196, 180))
    for x in (0.2, 0.65):
        d.rectangle([w * x, h * 0.35, w * (x + 0.13), h * 0.55], fill=(60, 72, 84))
    d.rectangle([w * 0.45, h * 0.58, w * 0.55, h * 0.9], fill=(96, 62, 40))
    noise = np.random.default_rng(1).normal(0, 9, (h, w, 1))
    return Image.fromarray(np.clip(np.asarray(img) + noise, 0, 255).astype(np.uint8))


def encode(img: Image.Image, fmt="JPEG", **kw) -> bytes:
    buf = io.BytesIO()
    img.save(buf, fmt, **kw)
    return buf.getvalue()


@pytest.fixture(scope="session")
def server():
    with TestClient(app) as c:
        yield c


@pytest.fixture(autouse=True)
def fresh_limits():
    """All tests share one address, so each starts with new counts."""
    limiter.clear()


@pytest.fixture
def client(server):
    c = TestClient(app)
    c.post("/api/auth/guest")
    return c


@pytest.fixture(scope="session")
def jpg():
    return encode(house_image())


@pytest.fixture
def project(client, jpg):
    r = client.post(
        "/api/projects/upload", files={"file": ("house.jpg", jpg, "image/jpeg")}, data={"name": "Test home"}
    )
    assert r.status_code == 201, r.text
    return r.json()


def rect(x, y, w, h):
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


@pytest.fixture
def ready(client, project):
    """Project with wall, window, door, balcony, pillar and railing."""
    regions = [
        {"type": "main_wall", "polygon": rect(120, 180, 960, 630)},
        {"type": "window", "polygon": rect(240, 315, 156, 180)},
        {"type": "door", "polygon": rect(540, 522, 120, 288)},
        {"type": "balcony", "polygon": rect(700, 560, 300, 100)},
        {"type": "pillar", "polygon": rect(150, 500, 40, 310)},
        {"type": "railing", "polygon": rect(700, 480, 300, 80)},
    ]
    r = client.post(f"/api/projects/{project['id']}/regions", json={"regions": regions})
    assert r.status_code == 201, r.text
    return r.json()


def region(p, type_):
    return next(r for r in p["regions"] if r["type"] == type_)


def assign(client, p, type_, material, **kw):
    body = {"design_id": p["active_design_id"], "region_ids": [region(p, type_)["id"]], "material_id": material, **kw}
    return client.post(f"/api/projects/{p['id']}/assignments", json=body)


@pytest.fixture
def furnished(client, ready):
    for type_, material in [
        ("main_wall", "paint-weatherproof"),
        ("balcony", "stone-ledge"),
        ("pillar", "tile-stone-look"),
        ("railing", "railing-glass"),
    ]:
        r = assign(client, ready, type_, material)
        assert r.status_code == 201, r.text
    return r.json()
