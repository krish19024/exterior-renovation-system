"""Protection against heavy use: attempts, body sizes, quotas, the AI queue and Windows network paths."""

import asyncio
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import numpy as np
import pytest
from conftest import encode, house_image, rect
from fastapi.testclient import TestClient
from PIL import Image
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app import main
from app.main import app
from app.routes import materials
from app.services import images, limits, segmentation, workflow

LOGIN = {"email": "limits@example.com", "password": "correct horse"}


def _from(host: str) -> TestClient:
    return TestClient(app, client=(host, 1234))


def _wrong(c: TestClient, email=LOGIN["email"]):
    return c.post("/api/auth/login", json={"email": email, "password": "wrong password"})


def test_password_guessing_is_stopped(server):
    c = _from("203.0.113.1")
    c.post("/api/auth/register", json={"name": "Asha", **LOGIN})
    assert [_wrong(c).status_code for _ in range(11)] == [401] * 10 + [429]
    refused = c.post("/api/auth/login", json=LOGIN)  # even the right password has to wait
    assert refused.status_code == 429 and int(refused.headers["retry-after"]) > 0
    assert "Try again in" in refused.json()["detail"]
    # The owner, at another address, is not locked out by one attacker
    assert _from("203.0.113.2").post("/api/auth/login", json=LOGIN).status_code == 200


def test_guessing_from_many_addresses_is_stopped(server):
    answers = [_wrong(_from(f"198.51.100.{n // 5}"), "nobody@example.com").status_code for n in range(51)]
    assert answers == [401] * 50 + [429]


def test_one_address_cannot_try_many_accounts(server):
    c = _from("203.0.113.3")
    assert [_wrong(c, f"p{n}@example.com").status_code for n in range(31)] == [401] * 30 + [429]


def test_signing_in_clears_the_failed_attempts(server):
    c = _from("203.0.113.4")
    login = {**LOGIN, "email": "clears@example.com"}
    c.post("/api/auth/register", json={"name": "Asha", **login})
    for _ in range(2):
        assert all(_wrong(c, login["email"]).status_code == 401 for _ in range(9))
        assert c.post("/api/auth/login", json=login).status_code == 200


def test_guests_and_accounts_per_address_are_limited(server):
    guests = [_from("203.0.113.5").post("/api/auth/guest").status_code for _ in range(121)]
    assert guests == [201] * 120 + [429]
    accounts = [
        _from("203.0.113.5")
        .post("/api/auth/register", json={"name": "A", "email": f"r{n}@example.com", "password": "long enough"})
        .status_code
        for n in range(21)
    ]
    assert accounts == [201] * 20 + [429]


def test_limits_end_and_old_counts_are_dropped(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(limits.time, "monotonic", lambda: now[0])
    limiter = limits.Limiter()
    assert [limiter.hit("a", 2, 10) for _ in range(3)] == [0, 0, 10]
    now[0] += 10
    assert limiter.hit("a", 2, 10) == 0
    now[0] += 100
    limiter.hit("b", 2, 10)
    assert list(limiter._hits) == ["b"]


@pytest.mark.parametrize(
    "host, same",
    [("2001:db8:1:2::1", "2001:db8:1:2:ffff::9"), ("::ffff:203.0.113.9", "203.0.113.9")],
)
def test_one_visitor_is_one_address(host, same):
    a, b = (limits.address(SimpleNamespace(client=SimpleNamespace(host=h))) for h in (host, same))
    assert a == b


async def _seen_address(trusted: str, forwarded: str) -> str:
    seen = {}

    async def inner(scope, receive, send):
        seen.update(scope)

    scope = {"type": "http", "client": ("10.0.0.7", 1), "headers": [(b"x-forwarded-for", forwarded.encode())]}
    await ProxyHeadersMiddleware(inner, trusted)(scope, None, None)
    return seen["client"][0]


@pytest.mark.parametrize("file", ["Dockerfile", "deploy/huggingface/Dockerfile"])
def test_an_invented_address_is_not_believed(file):
    text = (main.APP_DIR.parent.parent / file).read_text(encoding="utf-8")
    trusted = next(line.split("=", 1)[1] for line in text.splitlines() if line.startswith("ENV FORWARDED_ALLOW_IPS="))
    # The visitor sends 1.2.3.4, and the proxy adds the real address behind it
    assert asyncio.run(_seen_address(trusted, "1.2.3.4, 203.0.113.8")) == "203.0.113.8"
    assert "allow-ips='*'" not in text


# --- Body size ---------------------------------------------------------------------------------------------------


def _endless(megabytes: int, sent: list):
    for _ in range(megabytes):
        sent.append(1)
        yield b" " * 1024 * 1024


def test_large_bodies_are_refused_without_signing_in(server):
    c = _from("203.0.113.6")
    big = b'{"email": "' + b"a" * 2_000_000 + b'"}'
    assert c.post("/api/auth/login", content=big, headers={"content-type": "application/json"}).status_code == 413
    photo = {"file": ("house.jpg", b"x" * 17 * 1024 * 1024, "image/jpeg")}
    assert c.post("/api/projects/upload", files=photo).status_code == 413
    # Without a content length the server has to count
    r = c.post("/api/auth/login", content=_endless(3, []), headers={"content-type": "application/json"})
    assert r.status_code == 413


def test_a_photo_just_over_the_limit_still_gets_the_clear_message(client):
    r = client.post("/api/projects/upload", files={"file": ("a.jpg", b"x" * (15 * 1024 * 1024 + 9), "image/jpeg")})
    assert r.status_code == 422 and "larger than 15 MB" in r.json()["detail"]["message"]


def test_the_largest_allowed_set_of_outlines_fits(client, project):
    # 60 sections with 400 points each must fail on their shape, not on their size
    outline = [[1234.123456 + i % 2, 1034.123456 + i % 3] for i in range(400)]
    body = {"regions": [{"type": "window", "polygon": outline, "name": "x" * 80}] * 60}
    r = client.post(f"/api/projects/{project['id']}/regions", json=body)
    assert r.status_code == 422
    body = {"regions": [{"type": "window", "polygon": outline + [[1, 1]]}]}
    r = client.post(f"/api/projects/{project['id']}/regions", json=body)
    assert r.status_code == 422 and "400" in r.json()["detail"]


# --- Quotas and heavy work -----------------------------------------------------------------------------------------


def test_projects_and_materials_have_a_quota(client, project, jpg, monkeypatch):
    monkeypatch.setattr(limits, "MAX_GUEST_PROJECTS", 2)
    monkeypatch.setattr(limits, "MAX_PROJECTS", 3)
    assert client.post("/api/projects", json={"name": "Two"}).status_code == 201
    full = client.post("/api/projects", json={"name": "Three"})
    assert full.status_code == 409 and "2 projects" in full.json()["detail"]
    photo = {"file": ("house.jpg", jpg, "image/jpeg")}
    assert client.post("/api/projects/upload", files=photo).status_code == 409
    assert client.post("/api/projects/sample").status_code == 409
    # A new photo for a project that is already there is still fine
    assert client.post("/api/projects/upload", files=photo, data={"project_id": project["id"]}).status_code == 201
    client.post("/api/auth/register", json={"name": "A", "email": "quota@example.com", "password": "long enough"})
    assert client.post("/api/projects", json={"name": "Three"}).status_code == 201

    monkeypatch.setattr("app.routes.materials.MAX_MATERIALS", 1)
    rates = {"coverage": 100, "material_rate": 1, "labour_rate": 1}
    m = {"name": "Mine", "category": "Paint", "calc_type": "paint", **rates}
    answers = [client.post("/api/materials", json=m) for _ in range(2)]
    assert [r.status_code for r in answers] == [201, 409], answers[0].text


def test_expensive_requests_are_limited_across_guests(client, project, monkeypatch):
    monkeypatch.setattr(segmentation, "detect_regions", lambda *_: {"regions": [], "notes": []})
    url = f"/api/projects/{project['id']}/regions/detect"
    assert [client.post(url).status_code for _ in range(11)] == [200] * 10 + [429]
    # New guests at the same address: the rest of its 40 requests, then no more
    answers = []
    for _ in range(4):
        c = TestClient(app)
        c.post("/api/auth/guest")
        answers += [c.post("/api/projects/missing/regions/detect").status_code for _ in range(10)]
    assert answers == [404] * 30 + [429] * 10


def test_a_full_ai_queue_answers_at_once_and_recovers(client, project, monkeypatch):
    monkeypatch.setattr(limits, "MAX_AI_REQUESTS_EACH", 1)
    started, finish = threading.Event(), threading.Event()

    def slow(*_):
        started.set()
        finish.wait(20)
        return {"regions": [], "notes": []}

    monkeypatch.setattr(segmentation, "detect_regions", slow)
    url = f"/api/projects/{project['id']}/regions/detect"
    first = []
    t = threading.Thread(target=lambda: first.append(client.post(url).status_code))
    t.start()
    try:
        assert started.wait(20)
        busy = client.post(url)
        assert busy.status_code == 503 and "busy" in busy.json()["detail"]
    finally:
        finish.set()
        t.join()
    assert first == [200]
    assert client.post(url).status_code == 200
    # A failure gives the place back as well
    assert client.post("/api/projects/missing/regions/detect").status_code == 404
    assert not limits._working


def test_uploads_stop_before_the_disk_is_full(client, jpg, monkeypatch):
    monkeypatch.setattr(limits.shutil, "disk_usage", lambda _: SimpleNamespace(free=1))
    r = client.post("/api/projects/upload", files={"file": ("house.jpg", jpg, "image/jpeg")})
    assert r.status_code == 507


# --- Large photos --------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("fmt, mode", [("PNG", "RGB"), ("PNG", "RGBA"), ("PNG", "L"), ("JPEG", "RGB")])
@pytest.mark.parametrize("turned", [None, 6, "text"])
def test_a_very_large_photo_gives_the_same_picture(monkeypatch, fmt, mode, turned):
    exif = Image.Exif()
    if turned == 6:
        exif[0x0112] = turned
    elif turned:  # a damaged tag: text where a number belongs
        exif = b"Exif\0\0II*\0\x08\0\0\0\x01\0\x12\x01\x02\0\x03\0\0\0ab\0\0\0\0\0\0"
    photo = encode(house_image((2401, 1801)).convert(mode), fmt, exif=exif)
    monkeypatch.setattr(images.get_settings(), "working_max_side", 800)
    normal, size = images._working_copy(photo)
    monkeypatch.setattr(images, "_HALVE_ABOVE", 4_000_000)
    large, large_size = images._working_copy(photo)
    assert size == large_size == ((1801, 2401) if turned == 6 else (2401, 1801))
    assert abs(normal.width - large.width) <= 2 and abs(normal.height - large.height) <= 2
    a, b = (np.asarray(i.resize((300, 300), Image.Resampling.BOX)).astype(int) for i in (normal, large))
    assert abs(a - b).mean() < 2


def test_photos_are_unpacked_one_at_a_time(monkeypatch, jpg):
    inside, most = [], []
    real = images._working_copy

    def watched(data):
        inside.append(1)
        most.append(len(inside))
        time.sleep(0.02)
        try:
            return real(data)
        finally:
            inside.pop()

    monkeypatch.setattr(images, "_working_copy", watched)
    with ThreadPoolExecutor(6) as pool:
        list(pool.map(lambda n: images.validate_and_store(jpg, f"parallel{n}"), range(6)))
    assert most == [1] * 6


# --- Pictures, reports and textures ------------------------------------------------------------------------------


@pytest.mark.parametrize("what", ["picture", "report"])
def test_a_full_picture_queue_answers_at_once_and_recovers(client, furnished, monkeypatch, what):
    monkeypatch.setattr(limits, "MAX_RENDERS_EACH", 1)
    started, finish, real = threading.Event(), threading.Event(), workflow.render_overlay

    def slow(*a):
        started.set()
        finish.wait(20)
        return real(*a)

    monkeypatch.setattr(workflow, "render_overlay", slow)
    url = f"/api/projects/{furnished['id']}"
    body = {"design_id": furnished["active_design_id"]}
    ask = {
        "picture": lambda: client.post(f"{url}/redesign", json=body).status_code,
        "report": lambda: client.get(f"{url}/report").status_code,
    }
    with ThreadPoolExecutor(1) as pool:
        first = pool.submit(ask["picture"])
        try:
            assert started.wait(20)
            assert ask[what]() == 503
            # Another visitor still gets a place
            other = TestClient(app)
            other.post("/api/auth/guest")
            assert other.post("/api/projects/missing/redesign", json=body).status_code == 404
        finally:
            finish.set()
        assert first.result() == 200
    assert ask[what]() == 200
    assert not limits._rendering


def test_only_two_pictures_are_drawn_at_the_same_time(client, furnished, monkeypatch):
    now, most, guard, real = [], [], threading.Lock(), workflow.render_overlay

    def watched(*a):
        with guard:
            now.append(1)
            most.append(len(now))
        time.sleep(0.2)
        try:
            return real(*a)
        finally:
            with guard:
                now.pop()

    monkeypatch.setattr(workflow, "render_overlay", watched)
    url = f"/api/projects/{furnished['id']}"
    designs = [furnished["active_design_id"]]
    for _ in range(2):
        p = client.post(f"{url}/designs", json={"copy_from": designs[0]}).json()
        designs.append(p["active_design_id"])
    with ThreadPoolExecutor(3) as pool:
        r = list(pool.map(lambda d: client.post(f"{url}/redesign", json={"design_id": d}).status_code, designs))
    assert r == [200] * 3 and len(most) == 3 and max(most) == 2


def test_textures_need_a_session_and_are_limited(server, client):
    url = "/api/materials/textures/flat?color=c0ffee"
    assert TestClient(app).get(url).status_code == 401
    r = client.get(url)
    assert r.status_code == 200 and r.headers["cache-control"].startswith("private")
    assert [client.get(url).status_code for _ in range(240)] == [200] * 239 + [429]


def test_textures_are_drawn_one_at_a_time(monkeypatch):
    now, most = [], []

    def watched(*_):
        now.append(1)
        most.append(len(now))
        time.sleep(0.02)
        now.pop()
        return b"x"

    monkeypatch.setattr(materials, "_swatch", watched)
    monkeypatch.setattr(materials, "_one_texture", asyncio.Semaphore(1))

    async def many():
        db = SimpleNamespace(rollback=lambda: None)
        await asyncio.gather(*(materials.texture("flat", "ffffff", 1, 1, db) for _ in range(8)))

    asyncio.run(many())
    assert most == [1] * 8


# --- Windows network paths -------------------------------------------------------------------------------------------


@pytest.mark.skipif(not main.settings.frontend_dist.exists(), reason="the website is not built")
def test_network_paths_never_reach_the_file_system(server, monkeypatch):
    touched = []
    real = type(main.settings.frontend_dist).resolve
    monkeypatch.setattr(
        type(main.settings.frontend_dist), "resolve", lambda p, *a, **k: touched.append(str(p)) or real(p, *a, **k)
    )
    for path in ("//host.invalid/share/x", "/host.invalid/x", "\\\\host.invalid\\share\\x", "C:/x", "a\\..\\b", "x:y"):
        page = main.frontend(path)
        assert str(page.path).endswith("index.html")
    assert touched == []
    assert str(main.frontend("favicon.svg").path).endswith("favicon.svg")
    assert str(main.frontend("../package.json").path).endswith("index.html")


def test_outline_helper_still_accepts_a_normal_section(client, project):
    body = {"regions": [{"type": "main_wall", "polygon": rect(120, 180, 960, 630)}]}
    assert client.post(f"/api/projects/{project['id']}/regions", json=body).status_code == 201
