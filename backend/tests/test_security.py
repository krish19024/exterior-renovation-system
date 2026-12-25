"""Sessions, password storage, private photo data, response headers and error texts."""

import hashlib
import logging

import pytest
from conftest import encode, house_image
from fastapi.testclient import TestClient
from PIL import Image

from app.config import get_settings
from app.database import SessionLocal
from app.main import app
from app.models import Project, User
from app.services import auth, limits, llm_reader


def _account(c: TestClient, email: str) -> dict:
    login = {"email": email, "password": "correct horse"}
    assert c.post("/api/auth/register", json={"name": "Asha", **login}).status_code == 201
    return login


def test_an_older_session_does_not_open_the_account(client, project):
    def copy() -> TestClient:
        c = TestClient(app)
        c.cookies.set(auth.COOKIE, client.cookies[auth.COOKIE])
        return c

    guest = copy()
    assert guest.get("/api/auth/me").json()["guest"]
    login = _account(client, "session@example.com")
    assert guest.get("/api/auth/me").json() is None
    assert len(client.get("/api/projects").json()) == 1  # the user keeps the work
    before = copy()
    client.post("/api/auth/login", json=login)
    assert before.get("/api/auth/me").json() is None
    # Another device of the same person stays signed in
    phone = TestClient(app)
    phone.post("/api/auth/login", json=login)
    assert client.get("/api/auth/me").json()["email"] == login["email"]


def test_old_passwords_still_work_and_are_stored_again(client):
    login = _account(client, "old-hash@example.com")
    salt = b"0123456789abcdef"
    digest = hashlib.scrypt(login["password"].encode(), salt=salt, n=2**14, r=8, p=1)
    with SessionLocal() as db:
        user = db.query(User).filter_by(email=login["email"]).one()
        user.password_hash = f"{salt.hex()}${digest.hex()}"
        db.commit()
    c = TestClient(app)
    assert c.post("/api/auth/login", json={**login, "password": "wrong"}).status_code == 401
    for _ in range(2):
        assert c.post("/api/auth/login", json=login).status_code == 200
    with SessionLocal() as db:
        stored = db.query(User).filter_by(email=login["email"]).one().password_hash
    assert not auth.needs_new_hash(stored) and auth.verify_password(login["password"], stored)


def test_no_file_keeps_the_location_of_the_house(client):
    exif = Image.Exif()
    exif.get_ifd(0x8825)[1] = "N"
    photo = encode(house_image(), exif=exif)
    r = client.post("/api/projects/upload", files={"file": ("house.jpg", photo, "image/jpeg")}).json()
    files = list(get_settings().uploads_dir.glob(f"{r['id']}_*"))
    assert len(files) == 1
    with Image.open(files[0]) as img:
        assert not img.getexif()
    with SessionLocal() as db:
        assert db.get(Project, r["id"]).original_path is None
    client.delete(f"/api/projects/{r['id']}")
    assert not files[0].exists()


def test_every_answer_has_security_headers(server):
    for path in ("/api/health", "/", "/api/none"):
        h = server.get(path).headers
        assert h["x-content-type-options"] == "nosniff"
        assert "frame-ancestors 'self'" in h["content-security-policy"]
        assert "strict-transport-security" not in h
    assert "content-security-policy" not in server.get("/docs").headers
    secure = TestClient(app, base_url="https://testserver")
    r = secure.post("/api/auth/guest")
    assert "Secure" in r.headers["set-cookie"] and r.headers["strict-transport-security"]
    assert "Secure" not in TestClient(app).post("/api/auth/guest").headers["set-cookie"]


def test_library_errors_are_not_shown(client, monkeypatch):
    def broken(*_):
        raise ValueError("internal detail")

    monkeypatch.setattr("app.routes.estimation.calculate_costs", broken)
    item = {"calc_type": "paint", "measure": 1, "material_rate": 1}
    r = client.post("/api/estimation/calculate", json={"items": [item]})
    assert r.status_code == 500 and "internal" not in r.text


@pytest.mark.parametrize("previous", ['{"budget": 1e999}', '{"budget": -5}', '{"wants": [' + "{}," * 40 + "{}]}"])
def test_an_impossible_earlier_brief_is_refused(client, furnished, previous):
    r = client.post(
        f"/api/projects/{furnished['id']}/assistant",
        content=f'{{"message": "slate on the pillar", "previous": {previous}}}',
        headers={"content-type": "application/json"},
    )
    assert r.status_code == 422, r.text


def test_failed_sign_ins_are_logged_without_private_data(client, caplog):
    login = _account(client, "logged@example.com")
    with caplog.at_level(logging.INFO, "uvicorn.error"):
        for _ in range(11):
            client.post("/api/auth/login", json={**login, "password": "secret guess"})
    assert "Sign-in failed" in caplog.text and "Limit reached" in caplog.text
    assert login["email"] not in caplog.text and "secret guess" not in caplog.text


def test_paid_services_have_a_daily_limit(client, furnished, monkeypatch):
    monkeypatch.setattr("app.routes.projects.provider", lambda: "openai")
    monkeypatch.setattr("app.routes.projects.workflow.render_design", lambda *_: None)
    url, design = f"/api/projects/{furnished['id']}", furnished["active_design_id"]
    ask = {"design_id": design, "mode": "ai"}
    assert [client.post(f"{url}/redesign", json=ask).status_code for _ in range(21)] == [200] * 20 + [429]
    assert client.post(f"{url}/redesign", json={**ask, "mode": "overlay"}).status_code == 200
    # The Claude reader counts too, before anything is sent
    monkeypatch.setattr(llm_reader, "enabled", lambda: True)
    monkeypatch.setattr(limits, "check_paid", lambda *_: limits.check("paid", 0, 1))
    assert client.post(f"{url}/assistant", json={"message": "modern look"}).status_code == 429


@pytest.mark.parametrize("field", ["coverage", "tile_width_ft"])
def test_next_to_nothing_is_not_a_size(client, furnished, field):
    item = {"calc_type": "tile", "measure": 10, "material_rate": 1, "tile_width_ft": 1, "tile_height_ft": 1}
    r = client.post("/api/estimation/calculate", json={"items": [{**item, field: 1e-320}]})
    assert r.status_code == 422, r.text
    url = f"/api/projects/{furnished['id']}"
    a = furnished["designs"][0]["assignments"][0]["id"]
    assert client.put(f"{url}/assignments/{a}", json={field: 1e-320}).status_code == 422
    assert client.get(f"{url}/estimation").status_code == 200
