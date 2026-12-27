import io
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx
import numpy as np
import pytest
from conftest import assign, encode, house_image, rect, region
from fastapi.testclient import TestClient
from PIL import Image, ImageFilter
from pypdf import PdfReader
from reportlab.platypus import Paragraph

from app.config import get_settings
from app.main import app
from app.services import ai_redesign, limits, workflow
from app.services.report import BODY, _text, inr


def upload(client, data, name="house.jpg", **form):
    return client.post("/api/projects/upload", files={"file": (name, data, "image/jpeg")}, data=form)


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


def test_deleting_a_project_while_its_picture_is_made(client, furnished, monkeypatch):
    folder, real = get_settings().generated_dir, workflow.render_overlay

    def slow(*args):
        picture = real(*args)
        assert client.delete(f"/api/projects/{furnished['id']}").status_code == 204
        return picture

    monkeypatch.setattr(workflow, "render_overlay", slow)
    design = furnished["active_design_id"]
    r = client.post(f"/api/projects/{furnished['id']}/redesign", json={"design_id": design})
    assert r.status_code == 404, r.text
    assert not list(folder.glob(f"{design}*")), "no picture of a deleted project stays behind"
    assert not limits._rendering, "the place in the queue is free again"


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


# --- Found in the full test of 24 December 2026


def test_phone_jpg_with_extra_pictures(client):
    """Many phones save MPO files with a .jpg name."""
    buf = io.BytesIO()
    house_image().save(buf, "MPO", save_all=True, append_images=[house_image((600, 450))])
    p = upload(client, buf.getvalue()).json()
    assert (p["image"]["width"], p["image"]["height"]) == (1200, 900)


def test_16_bit_greyscale_is_not_blown_out(client):
    grey = np.asarray(house_image().convert("L")).astype(np.uint16) * 257
    assert upload(client, encode(Image.fromarray(grey), "PNG"), "h.png").status_code == 201


def test_section_names_stay_unique(client, project):
    url = f"/api/projects/{project['id']}/regions"
    window = [{"type": "window", "polygon": rect(240, 315, 156, 180)}]
    for _ in range(3):
        p = client.post(url, json={"regions": window}).json()
    client.delete(f"{url}/{p['regions'][0]['id']}")
    p = client.post(url, json={"regions": window}).json()
    assert sorted(r["name"] for r in p["regions"]) == ["Window", "Window 2", "Window 3"]


def test_guest_projects_move_into_an_existing_account(client, project):
    login = {"email": f"{uuid.uuid4().hex}@example.com", "password": "long enough"}
    owner = TestClient(app)
    owner.post("/api/auth/register", json={"name": "Asha", **login})
    owner.post("/api/projects", json={"name": "Older"})
    material = {"name": "Mine", "category": "Paint", "calc_type": "paint", "material_rate": 5, "labour_rate": 1}
    client.post("/api/materials", json=material)
    assert client.post("/api/auth/login", json={**login, "password": "wrong"}).status_code == 401
    assert len(client.get("/api/projects").json()) == 1  # a failed attempt changes nothing
    client.post("/api/auth/login", json=login)
    assert {p["name"] for p in client.get("/api/projects").json()} == {"Older", "Test home"}
    assert "Mine" in [m["name"] for m in client.get("/api/materials").json()]
    # Signing in again from the account itself must not move or delete anything
    client.post("/api/auth/login", json=login)
    assert len(client.get("/api/projects").json()) == 2


def test_hindi_and_gujarati_reach_the_report(client, furnished):
    url = f"/api/projects/{furnished['id']}"
    client.put(url, json={"name": "પટેલ નિવાસ, मेरा घर, office", "notes": "Line one\nमुख्य दीवार <b>"})
    pdf = PdfReader(io.BytesIO(client.get(f"{url}/report").content))
    fonts = str([f["/BaseFont"] for f in (o.get_object() for o in pdf.pages[0]["/Resources"]["/Font"].values())])
    assert "Devanagari" in fonts and "Gujarati" in fonts
    text = pdf.pages[0].extract_text()
    assert "office" in text and "<b>" in text  # English letters stay separate, so text can be copied


def test_hindi_letters_are_joined():
    """The short i is typed after its letter but drawn before it. Without shaping it lands in the wrong place."""
    assert _text("(निवास), ff") == '<font name="NotoDevanagari">(निवास),</font> ff'  # one font per word
    p = Paragraph(_text("निवास office"), BODY)
    p.wrap(500, 100)
    drawn = "".join(w.text for w in p.blPara.lines[0].words)
    assert drawn.index("न") > 0 and "office" in drawn


def test_a_section_change_brings_the_project_to_the_top(client, jpg):
    first, second = (upload(client, jpg).json() for _ in range(2))
    assert client.get("/api/projects").json()[0]["id"] == second["id"]
    client.post(
        f"/api/projects/{first['id']}/regions", json={"regions": [{"type": "gate", "polygon": rect(10, 10, 90, 90)}]}
    )
    assert client.get("/api/projects").json()[0]["id"] == first["id"]


def test_nan_points_are_not_stored(client, ready):
    url = f"/api/projects/{ready['id']}/measurements"
    body = '{"calibration": {"mode": "line", "points": [[NaN, 1], [200, 3]], "length_ft": 5}}'
    assert client.post(url, content=body, headers={"content-type": "application/json"}).status_code == 422
    assert client.get(url).json()["calibration"] is None


def test_changes_at_the_same_moment(client, project):
    url = f"/api/projects/{project['id']}"

    def add(i):
        return client.post(
            f"{url}/regions", json={"regions": [{"type": "window", "polygon": rect(20 + i, 20, 90, 90)}]}
        )

    def register(_):
        body = {"name": "A", "email": "twice@example.com", "password": "purple wall 71"}
        return TestClient(app).post("/api/auth/register", json=body)

    with ThreadPoolExecutor(6) as pool:
        sections = [r.status_code for r in pool.map(add, range(6))]
        designs = [r.status_code for r in pool.map(lambda _: client.post(f"{url}/designs", json={}), range(14))]
        accounts = [r.status_code for r in pool.map(register, range(4))]
    assert sections == [201] * 6
    assert sorted(designs) == [201] * 11 + [409] * 3  # one design was there already, and 12 is the limit
    assert sorted(accounts) == [201] + [409] * 3
    p = client.get(url).json()
    assert len({r["code"] for r in p["regions"]}) == 6
    assert sorted(d["version"] for d in p["designs"]) == list(range(1, 13))


def test_limits_hold_at_the_same_moment(client, monkeypatch, jpg):
    from app.config import get_settings
    from app.routes import materials

    monkeypatch.setattr(limits, "MAX_GUEST_PROJECTS", 3)
    monkeypatch.setattr(materials, "MAX_MATERIALS", 3)
    paint = {
        "name": "Mine",
        "category": "Paint",
        "calc_type": "paint",
        "color": "#aabbcc",
        "material_rate": 20,
        "labour_rate": 9,
    }
    photo = {"file": ("house.jpg", jpg, "image/jpeg")}
    before = set(get_settings().uploads_dir.iterdir())
    with ThreadPoolExecutor(6) as pool:
        samples = {r.json()["id"] for r in pool.map(lambda _: client.post("/api/projects/sample"), range(6))}
        mine = [r.status_code for r in pool.map(lambda _: client.post("/api/materials", json=paint), range(6))]
        photos = [r.status_code for r in pool.map(lambda _: client.post("/api/projects/upload", files=photo), range(3))]
    assert len(samples) == 1
    assert sorted(mine) == [201] * 3 + [409] * 3
    assert sorted(photos) == [201] * 2 + [409]
    assert len(set(get_settings().uploads_dir.iterdir()) - before) == 3  # sample, two photos; not the refused one


def test_a_reference_outside_the_photo_is_refused(client, project):
    url = f"/api/projects/{project['id']}/measurements"
    for far in (-5, 1e300):
        line = {"mode": "line", "points": [[10, 10], [far, 10]], "length_ft": 7}
        r = client.post(url, json={"calibration": line})
        assert r.status_code == 422 and "inside the photo" in str(r.json())
    corner = {
        "mode": "line",
        "points": [[0, 0], [project["image"]["width"], project["image"]["height"]]],
        "length_ft": 7,
    }
    assert client.post(url, json={"calibration": corner}).status_code == 200


def test_saved_totals_follow_every_change(client, furnished):
    """The project list and the design show the saved total, so it may never be older than the design."""
    url, design = f"/api/projects/{furnished['id']}", furnished["active_design_id"]
    client.post(f"{url}/estimation", json={"design_id": design})
    wall, balcony = region(furnished, "main_wall")["id"], region(furnished, "balcony")["id"]
    given = {a["region_id"]: a["id"] for a in furnished["designs"][0]["assignments"]}
    changes = {
        "material": lambda: assign(client, furnished, "balcony", "paint-weatherproof"),
        "rate": lambda: client.put(f"{url}/assignments/{given[wall]}", json={"material_rate": 999}),
        "size": lambda: client.post(
            f"{url}/measurements", json={"regions": [{"region_id": balcony, "width_ft": 30, "height_ft": 4}]}
        ),
        "outline": lambda: client.put(f"{url}/regions/{wall}", json={"polygon": rect(120, 180, 700, 630)}),
        "new section": lambda: client.post(
            f"{url}/regions", json={"regions": [{"type": "window", "polygon": rect(420, 315, 100, 150)}]}
        ),
        "deleted section": lambda: client.delete(f"{url}/regions/{balcony}"),
        "removed material": lambda: client.delete(f"{url}/assignments/{given[wall]}"),
    }
    last = client.get("/api/projects").json()[0]["grand_total"]
    for name, change in changes.items():
        assert change().status_code < 300, name
        shown = client.get("/api/projects").json()[0]["grand_total"]
        assert shown == client.get(f"{url}/prices").json()["total"], name
        assert shown != last, name
        last = shown
    for a in client.get(f"{url}/assignments").json():
        client.delete(f"{url}/assignments/{a['id']}")
    assert client.get("/api/projects").json()[0]["grand_total"] is None


def test_floors_change_the_saved_total(client, project):
    url = f"/api/projects/{project['id']}"
    p = client.post(f"{url}/regions", json={"regions": [{"type": "main_wall", "polygon": rect(120, 180, 960, 630)}]})
    assign(client, p.json(), "main_wall", "paint-weatherproof")
    one = client.post(f"{url}/estimation").json()["grand_total"]
    two = client.put(url, json={"storeys": 2}).json()["grand_total"]
    assert two == pytest.approx(4 * one, rel=0.01)
    assert two == client.get(f"{url}/prices").json()["total"]


def test_unknown_region_options_are_refused(client, project):
    body = {"regions": [{"type": "gate", "polygon": rect(10, 10, 50, 50)}], "replace_suggestions": True}
    assert client.post(f"/api/projects/{project['id']}/regions", json=body).status_code == 422
