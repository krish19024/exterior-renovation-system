import io
from concurrent.futures import ThreadPoolExecutor

import httpx
import numpy as np
import pytest
from conftest import encode, house_image, rect
from fastapi.testclient import TestClient
from PIL import Image, ImageFilter
from pypdf import PdfReader

from app.config import get_settings
from app.main import app
from app.services import ai_redesign
from app.services.report import inr


def upload(client, data, name="house.jpg", **form):
    return client.post("/api/projects/upload", files={"file": (name, data, "image/jpeg")}, data=form)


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


# --- 17.1 Upload


def test_valid_jpg_and_png(client):
    for fmt in ("JPEG", "PNG"):
        r = upload(client, encode(house_image(), fmt))
        assert r.status_code == 201
        assert r.json()["message"] == "Image uploaded successfully."


@pytest.mark.parametrize(
    "data, code",
    [
        (b"hello, not an image", "unreadable"),
        (encode(house_image())[:4000], "unreadable"),
        (encode(house_image(), "GIF"), "bad_type"),
        (encode(house_image((300, 200))), "too_small"),
        (encode(Image.new("RGB", (1000, 800), (6, 6, 6))), "too_dark"),
        (encode(Image.new("RGB", (1000, 800), (254, 254, 254))), "overexposed"),
        (encode(house_image().filter(ImageFilter.GaussianBlur(40))), "blurred"),
        (b"", "empty"),
    ],
)
def test_bad_uploads_explain_themselves(client, data, code):
    before = len(client.get("/api/projects").json())
    r = upload(client, data)
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == code
    assert r.json()["detail"]["hint"]
    assert len(client.get("/api/projects").json()) == before, "a rejected photo must not leave an empty project"


def test_missing_file(client):
    assert client.post("/api/projects/upload").status_code == 400


def test_size_limit(client, monkeypatch, jpg):
    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    assert upload(client, jpg).json()["detail"]["code"] == "too_large"


def test_large_photo_resized_and_gps_removed(client):
    img = house_image((3000, 2200))
    exif = Image.Exif()
    exif[0x0112] = 6  # stored sideways
    exif.get_ifd(0x8825)[1] = "N"
    p = upload(client, encode(img, exif=exif)).json()
    assert (p["image"]["width"], p["image"]["height"]) == (1173, 1600)
    served = Image.open(io.BytesIO(client.get(p["image"]["url"]).content))
    assert not served.getexif()


# --- 17.2 Regions


def test_region_lifecycle(client, ready):
    pid = ready["id"]
    assert [r["code"] for r in ready["regions"]] == ["R1", "R2", "R3", "R4", "R5", "R6"]
    wall = region(ready, "main_wall")
    url = f"/api/projects/{pid}/regions/{wall['id']}"
    moved = rect(100, 180, 980, 630)
    client.put(url, json={"polygon": moved})
    client.put(url, json={"type": "parapet"})
    client.delete(f"/api/projects/{pid}/regions/{region(ready, 'window')['id']}")
    again = client.get(f"/api/projects/{pid}").json()  # reopen
    assert len(again["regions"]) == 5
    r = region(again, "parapet")
    assert r["polygon"] == moved and r["name"] == "Parapet wall"


def test_mask_is_black_and_white(client, ready):
    wall = region(ready, "main_wall")
    m = np.asarray(Image.open(io.BytesIO(client.get(f"/api/projects/{ready['id']}/regions/{wall['id']}/mask").content)))
    assert set(np.unique(m)) == {0, 255} and m[400, 600] == 255 and m[10, 10] == 0


@pytest.mark.parametrize("poly", [[], [[0, 0], [10, 10]], [[0, 0], [200, 200], [200, 0], [0, 200]]])
def test_invalid_outline(client, project, poly):
    r = client.post(f"/api/projects/{project['id']}/regions", json={"regions": [{"type": "gate", "polygon": poly}]})
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)


def test_manual_drawing_works_without_ai(client, project, monkeypatch):
    monkeypatch.setattr(get_settings(), "ai_segmentation_enabled", False)
    base = f"/api/projects/{project['id']}/regions"
    assert client.post(f"{base}/detect").status_code == 503
    one = {"regions": [{"type": "main_wall", "polygon": rect(100, 100, 500, 500)}]}
    assert client.post(base, json=one).status_code == 201
    assert client.post(f"{base}/confirm").json()["regions"][0]["confirmed"]


# --- 17.3 Materials


def test_catalogue(client):
    items = client.get("/api/materials").json()
    assert {m["category"] for m in items} == {
        "Paint",
        "Stone Cladding",
        "Tiles",
        "Texture Finish",
        "Glass Railing",
        "Metal Railing",
        "Panels",
    }
    assert client.get("/api/materials/paint-weatherproof").json()["material_rate"] == 350
    assert all(client.get(m["texture_url"]).headers["content-type"] == "image/jpeg" for m in items)


def test_change_material_updates_assignment(client, furnished):
    p = assign(client, furnished, "main_wall", "texture-rustic", color="#aabbcc").json()
    mine = [a for a in p["designs"][0]["assignments"] if a["region_id"] == region(p, "main_wall")["id"]]
    assert len(mine) == 1 and mine[0]["material_id"] == "texture-rustic" and mine[0]["color"] == "#aabbcc"


def test_windows_and_railings_are_protected(client, ready):
    assert assign(client, ready, "window", "paint-weatherproof").status_code == 422
    assert assign(client, ready, "railing", "paint-weatherproof").status_code == 422
    assert assign(client, ready, "main_wall", "railing-glass").status_code == 422


def test_second_design_leaves_first_unchanged(client, furnished):
    first = furnished["designs"][0]
    p = client.post(f"/api/projects/{furnished['id']}/designs", json={"copy_from": first["id"]}).json()
    assert len(p["designs"][1]["assignments"]) == 4
    p = assign(client, p, "main_wall", "texture-rustic").json()
    assert {a["material_id"] for a in p["designs"][0]["assignments"]} >= {"paint-weatherproof"}
    assert {a["material_id"] for a in p["designs"][1]["assignments"]} >= {"texture-rustic"}


def test_custom_material_rates_are_snapshotted(client, ready):
    body = {
        "name": "My paint",
        "category": "Paint",
        "calc_type": "paint",
        "coverage": 100,
        "coats": 2,
        "material_rate": 100,
        "labour_rate": 10,
    }
    m = client.post("/api/materials", json=body).json()
    p = assign(client, ready, "main_wall", m["id"]).json()
    url = f"/api/projects/{p['id']}/estimation"
    before = client.post(url).json()["grand_total"]
    client.put(f"/api/materials/{m['id']}", json={**body, "material_rate": 999})
    assert client.post(url).json()["grand_total"] == before
    client.delete(f"/api/materials/{m['id']}")
    assert client.post(url).json()["grand_total"] == before
    assert client.put("/api/materials/paint-weatherproof", json=body).status_code == 403


# --- Redesign


def pixels(client, url):
    return np.asarray(Image.open(io.BytesIO(client.get(url).content)).convert("RGB")).astype(int)


def test_redesign_changes_only_selected_regions(client, furnished):
    p = client.post(
        f"/api/projects/{furnished['id']}/redesign", json={"design_id": furnished["active_design_id"]}
    ).json()
    d = p["designs"][0]
    assert d["image_url"] and not d["stale"]
    diff = np.abs(pixels(client, d["image_url"]) - pixels(client, p["image"]["url"])).mean(2)
    assert diff[:150].mean() < 1.5, "sky unchanged"
    assert diff[330:480, 255:380].mean() < 2.5, "window unchanged"
    assert diff[600:650, 720:980].mean() > 12, "balcony re-clad"
    p = assign(client, p, "main_wall", "texture-concrete").json()
    assert p["designs"][0]["stale"]


def test_overlay_is_exact_outside_regions():
    from app.services.masks import Shape
    from app.services.measurement import assumed_scale
    from app.services.renderer import Finish, render_overlay

    photo = np.asarray(house_image())
    s = Shape("a", "main_wall", rect(200, 200, 400, 300))
    scale = assumed_scale([s], 1, 900, {"door": 7, "window": 4, "storey": 10})
    out = render_overlay(photo, [s], {"a": Finish("brick", "#b0593c", 0.8, 0.25)}, scale)
    keep = np.ones(photo.shape[:2], bool)
    keep[194:507, 194:607] = False
    assert (out[keep] == photo[keep]).all()
    assert np.abs(out[250:450, 250:550].astype(int) - photo[250:450, 250:550]).mean() > 15


def _use_provider(monkeypatch, handler, name="openai"):
    s = get_settings()
    monkeypatch.setattr(s, "image_provider", name)
    monkeypatch.setattr(s, "openai_api_key", "test")
    monkeypatch.setattr(s, "stability_api_key", "test")
    real = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(ai_redesign.httpx, "post", real.post)


@pytest.mark.parametrize("name", ["openai", "stability"])
def test_ai_result_cannot_alter_the_rest_of_the_house(client, furnished, monkeypatch, name):
    import base64

    seen = {}

    def handler(request):
        seen["body"] = request.content
        magenta = encode(Image.new("RGB", (1536, 1024), (255, 0, 255)), "PNG")
        if name == "stability":
            return httpx.Response(200, content=magenta)
        return httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(magenta).decode()}]})

    _use_provider(monkeypatch, handler, name)
    body = {"design_id": furnished["active_design_id"], "mode": "ai"}
    p = client.post(f"/api/projects/{furnished['id']}/redesign", json=body).json()
    d = p["designs"][0]
    assert d["shown"] == "ai" and d["has_ai"]
    assert b"window positions" in seen["body"]
    out, photo = pixels(client, d["image_url"]), pixels(client, p["image"]["url"])
    assert np.abs(out[:150] - photo[:150]).mean() < 2
    assert np.abs(out[340:470, 265:370] - photo[340:470, 265:370]).mean() < 6
    assert out[300, 600, 0] > 230 and out[300, 600, 1] < 30


def test_ai_failure_keeps_the_overlay(client, furnished, monkeypatch):
    _use_provider(monkeypatch, lambda r: httpx.Response(429))
    body = {"design_id": furnished["active_design_id"], "mode": "ai"}
    r = client.post(f"/api/projects/{furnished['id']}/redesign", json=body)
    assert r.status_code == 502 and "over its limit" in r.json()["detail"]
    d = client.get(f"/api/projects/{furnished['id']}").json()["designs"][0]
    assert d["image_url"] and d["shown"] == "overlay"


# --- 17.4 to 17.6 Measurements and costs


def test_measurement_flow_and_labels(client, furnished):
    url = f"/api/projects/{furnished['id']}/measurements"
    m = client.get(url).json()
    assert m["scale"]["method"] == "assumption_estimate" and "door" in m["scale"]["note"]
    door = {"mode": "line", "points": [[540, 522], [540, 810]], "length_ft": 7.2, "label": "Door height"}
    m = client.post(url, json={"calibration": door}).json()
    assert m["scale"]["feet_per_pixel"] == pytest.approx(0.025)
    assert {r["method"] for r in m["regions"]} == {"reference_estimate"}
    wall = region(furnished, "main_wall")["id"]
    m = client.post(
        url, json={"regions": [{"region_id": wall, "width_ft": 24, "height_ft": 16, "on_site": True}]}
    ).json()
    row = next(r for r in m["regions"] if r["region_id"] == wall)
    assert row["method"] == "user_measured" and row["gross_area"] == 384
    m = client.post(url, json={"regions": [{"region_id": wall}]}).json()
    assert next(r for r in m["regions"] if r["region_id"] == wall)["method"] == "reference_estimate"


@pytest.mark.parametrize("bad", [0, -4, 1e9])
def test_bad_dimensions_refused(client, ready, bad):
    body = {"regions": [{"region_id": ready["regions"][0]["id"], "width_ft": bad}]}
    assert client.post(f"/api/projects/{ready['id']}/measurements", json=body).status_code == 422


def test_rate_change_recalculates(client, furnished):
    pid = furnished["id"]
    before = client.post(f"/api/projects/{pid}/estimation").json()
    line = next(x for x in before["lines"] if x["category"] == "Paint")
    url = f"/api/projects/{pid}/assignments/{line['assignment_id']}"
    client.put(url, json={"material_rate": 700})
    after = client.post(f"/api/projects/{pid}/estimation").json()
    new = next(x for x in after["lines"] if x["category"] == "Paint")
    assert new["material_cost"] == pytest.approx(line["material_cost"] * 2, abs=0.02)
    assert after["grand_total"] - before["grand_total"] == pytest.approx(line["material_cost"], abs=0.02)
    assert client.get("/api/materials/paint-weatherproof").json()["material_rate"] == 350
    client.put(url, json={"reset_rates": True})
    assert client.post(f"/api/projects/{pid}/estimation").json()["grand_total"] == before["grand_total"]
    assert client.put(url, json={"material_rate": -1}).status_code == 422


def test_stateless_calculator(client):
    item = {"calc_type": "area", "measure": 100, "coverage": 10, "material_rate": 200, "labour_rate": 30}
    r = client.post("/api/estimation/calculate", json={"items": [item]}).json()
    assert (r["material_cost"], r["labour_cost"], r["grand_total"]) == (2000, 3000, 5000)


# --- 17.7 Report


def test_report_matches_application(client, furnished):
    pid = furnished["id"]
    e = client.post(f"/api/projects/{pid}/estimation").json()
    r = client.get(f"/api/projects/{pid}/report")
    assert r.headers["content-type"] == "application/pdf"
    assert "test-home-renovation-report.pdf" in r.headers["content-disposition"]
    pdf = PdfReader(io.BytesIO(r.content))
    assert len(pdf.pages) >= 5
    # The large and the small "after" picture share one stored image
    assert len(pdf.pages[0].images) == 1 and len(pdf.pages[1].images) == 2
    text = " ".join(" ".join(p.extract_text() for p in pdf.pages).split())
    assert inr(e["grand_total"]) in text
    for x in e["lines"]:
        assert x["material_name"].split(",")[0] in text and inr(x["total_cost"]) in text
    for phrase in ("Assumptions and limitations", "not a construction quotation", "conceptual preview", pid):
        assert phrase in text


def test_indian_grouping():
    assert [inr(v) for v in (950, 13850, 1234567.5)] == ["₹950", "₹13,850", "₹12,34,567.50"]


def test_report_needs_materials(client, ready):
    assert client.get(f"/api/projects/{ready['id']}/report").status_code == 409


# --- Saving, isolation, accounts


def test_reopen_restores_everything(client, furnished):
    pid = furnished["id"]
    client.post(f"/api/projects/{pid}/redesign", json={"design_id": furnished["active_design_id"]})
    e = client.post(f"/api/projects/{pid}/estimation").json()
    p = client.get(f"/api/projects/{pid}").json()
    assert len(p["regions"]) == 6 and len(p["designs"][0]["assignments"]) == 4
    assert p["designs"][0]["grand_total"] == e["grand_total"] and p["designs"][0]["image_url"]


def test_users_cannot_reach_each_other(client, furnished):
    other = TestClient(app)
    pid = furnished["id"]
    assert other.get(f"/api/projects/{pid}").status_code == 401
    other.post("/api/auth/guest")
    for path in ("", "/image", "/regions", "/estimation", "/report", "/measurements"):
        assert other.get(f"/api/projects/{pid}{path}").status_code == 404
    assert other.delete(f"/api/projects/{pid}").status_code == 404
    assert other.get("/api/projects").json() == []


def test_projects_do_not_overwrite_each_other(client, furnished, jpg):
    second = upload(client, jpg, name="b.jpg").json()
    client.delete(f"/api/projects/{second['id']}")
    assert len(client.get(f"/api/projects/{furnished['id']}").json()["regions"]) == 6
    assert client.get(furnished["image"]["url"]).status_code == 200


def test_replacing_photo_clears_old_work(client, furnished, jpg):
    p = upload(client, jpg, project_id=furnished["id"]).json()
    assert p["regions"] == [] and p["designs"][0]["assignments"] == [] and p["designs"][0]["image_url"] is None


def test_guest_keeps_projects_after_registering(client, project):
    creds = {"email": "Owner@Example.com", "password": "long enough"}
    assert client.post("/api/auth/register", json={"name": "Asha", **creds}).status_code == 201
    fresh = TestClient(app)
    assert fresh.post("/api/auth/login", json={**creds, "password": "wrong"}).status_code == 401
    assert fresh.post("/api/auth/login", json=creds).json()["name"] == "Asha"
    assert fresh.get("/api/projects").json()[0]["id"] == project["id"]
    fresh.post("/api/auth/logout")
    assert fresh.get("/api/projects").status_code == 401


def test_simultaneous_users(server, jpg):
    def journey(n):
        c = TestClient(app)
        c.post("/api/auth/guest")
        p = upload(c, jpg, name=f"User {n}").json()
        c.post(
            f"/api/projects/{p['id']}/regions",
            json={"regions": [{"type": "main_wall", "polygon": rect(120, 180, 400 + n * 50, 500)}]},
        )
        p = assign(c, c.get(f"/api/projects/{p['id']}").json(), "main_wall", "paint-weatherproof").json()
        c.post(f"/api/projects/{p['id']}/redesign", json={"design_id": p["active_design_id"]})
        c.post(f"/api/projects/{p['id']}/estimation")
        mine = c.get("/api/projects").json()
        return len(mine), mine[0]["grand_total"]

    with ThreadPoolExecutor(6) as pool:
        results = list(pool.map(journey, range(6)))
    assert all(count == 1 and total > 0 for count, total in results)
    assert len({total for _, total in results}) == 6
