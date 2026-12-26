"""Changing the password, signing out elsewhere, deleting accounts and forgotten guests, and staying signed in."""

import re
from datetime import timedelta

import pytest
from conftest import encode, house_image
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.config import get_settings
from app.database import SessionLocal
from app.main import app
from app.models import Assignment, AuthSession, Design, Estimate, Material, Project, Region, User
from app.services import accounts, auth

OLD, NEW = "purple wall 71", "green gate 82"
OWNED = (Assignment, Design, Estimate, Material, Project, Region)


def _account(c: TestClient, email: str) -> dict:
    assert c.post("/api/auth/register", json={"name": "Asha", "email": email, "password": OLD}).status_code == 201
    return {"email": email, "password": OLD}


def _files(project_id: str) -> list:
    s = get_settings()
    return [f for d in (s.uploads_dir, s.generated_dir, s.reports_dir) for f in d.iterdir() if project_id in f.name]


def _rows() -> dict:
    with SessionLocal() as db:
        return {m.__name__: db.scalar(select(func.count()).select_from(m)) for m in OWNED}


def _other_device(login: dict) -> TestClient:
    c = TestClient(app)
    assert c.post("/api/auth/login", json=login).status_code == 200
    return c


def test_changing_the_password(client):
    login = _account(client, "change@example.com")
    phone = _other_device(login)
    assert client.put("/api/auth/password", json={"current": "wrong", "new": NEW}).status_code == 403
    assert phone.get("/api/auth/me").json()
    assert client.put("/api/auth/password", json={"current": OLD, "new": NEW}).status_code == 204
    assert client.get("/api/auth/me").json()["email"] == login["email"]
    assert phone.get("/api/auth/me").json() is None
    assert TestClient(app).post("/api/auth/login", json=login).status_code == 401
    _other_device({**login, "password": NEW})


def test_an_open_browser_cannot_guess_the_password(client):
    _account(client, "open-browser@example.com")
    answers = [client.put("/api/auth/password", json={"current": "x", "new": NEW}).status_code for _ in range(11)]
    assert answers == [403] * 10 + [429]


def test_signing_out_everywhere_else(client):
    login = _account(client, "others@example.com")
    phone = _other_device(login)
    assert client.post("/api/auth/logout-others").status_code == 204
    assert phone.get("/api/projects").status_code == 401
    assert client.get("/api/projects").status_code == 200


@pytest.mark.parametrize("password", ["password", "12345678", "PassWord1", "aaaaaaaaaa", "football"])
def test_well_known_passwords_are_refused(client, password):
    r = client.post("/api/auth/register", json={"name": "A", "email": "weak@example.com", "password": password})
    assert r.status_code == 422 and "easy to guess" in r.json()["detail"]


def test_deleting_an_account_removes_everything_and_nothing_else(client, project, furnished):
    neighbour = TestClient(app)
    neighbour.post("/api/auth/guest")
    photo = {"file": ("house.jpg", encode(house_image()), "image/jpeg")}
    kept = neighbour.post("/api/projects/upload", files=photo).json()["id"]
    login = _account(client, "delete@example.com")
    paint = {"name": "Mine", "category": "Paint", "calc_type": "paint", "material_rate": 5, "labour_rate": 1}
    client.post("/api/materials", json=paint)
    url = f"/api/projects/{furnished['id']}"
    assert client.get(f"{url}/report").status_code == 200
    before = _rows()
    assert len(_files(furnished["id"])) >= 2

    assert client.post("/api/auth/delete-account", json={"password": "wrong"}).status_code == 403
    assert _rows() == before
    assert client.post("/api/auth/delete-account", json={"password": OLD}).status_code == 204
    after = _rows()
    assert {k: before[k] - after[k] for k in before} == {
        "Assignment": 4, "Design": 1, "Estimate": 1, "Material": 1, "Project": 1, "Region": 6,
    }  # fmt: skip
    assert _files(furnished["id"]) == []
    assert client.get("/api/auth/me").json() is None
    assert TestClient(app).post("/api/auth/login", json=login).status_code == 401
    assert neighbour.get(f"/api/projects/{kept}/image").status_code == 200


def _guest_with_photo(days_old: int, session_days_left: int) -> tuple[TestClient, str, str]:
    c = TestClient(app)
    user = c.post("/api/auth/guest").json()["id"]
    photo = {"file": ("house.jpg", encode(house_image()), "image/jpeg")}
    project = c.post("/api/projects/upload", files=photo).json()["id"]
    with SessionLocal() as db:
        db.get(User, user).created_at = auth.now() - timedelta(days=days_old)
        db.scalar(select(AuthSession).filter_by(user_id=user)).expires_at = auth.now() + timedelta(
            days=session_days_left
        )
        db.commit()
    return c, user, project


def test_only_guests_who_stay_away_are_forgotten(server, monkeypatch):
    gone = _guest_with_photo(40, -1)
    active = _guest_with_photo(400, 3)
    recent = _guest_with_photo(5, -1)
    owner = _guest_with_photo(400, -1)
    with SessionLocal() as db:
        db.get(User, owner[1]).email = "long-ago@example.com"
        db.commit()

    monkeypatch.setattr(accounts, "_last_run", -accounts._DAY * 2)
    assert get_settings().guest_days == 0
    assert accounts.forget_old_guests() == 0  # nothing is ever deleted unless the owner asks for it
    monkeypatch.setattr(get_settings(), "guest_days", 30)
    monkeypatch.setattr(accounts, "_last_run", -accounts._DAY * 1000)
    assert accounts.forget_old_guests() == 1
    assert accounts.forget_old_guests() == 0  # at most once a day
    with SessionLocal() as db:
        assert db.get(User, gone[1]) is None and db.get(Project, gone[2]) is None
        assert all(db.get(User, u) and db.get(Project, p) for _, u, p in (active, recent, owner))
    assert _files(gone[2]) == []
    assert all(_files(p) for _, _, p in (active, recent, owner))


def test_coming_back_keeps_a_guest_signed_in(server):
    c, user, project = _guest_with_photo(28, 2)
    assert "set-cookie" in c.get("/api/auth/me").headers
    with SessionLocal() as db:
        ends = db.scalar(select(AuthSession).filter_by(user_id=user)).expires_at
    assert ends > auth.now() + timedelta(days=29)
    assert "set-cookie" not in c.get("/api/auth/me").headers  # not on every visit
    assert c.get(f"/api/projects/{project}").status_code == 200
    late, _, _ = _guest_with_photo(31, -1)
    assert late.get("/api/auth/me").json() is None  # an ended session does not come back


@pytest.mark.parametrize("fmt", ["GIF", "WEBP", "BMP", "TIFF"])
def test_other_photo_formats_get_a_clear_answer(client, fmt):
    r = client.post("/api/projects/upload", files={"file": ("a.jpg", encode(house_image(), fmt), "image/jpeg")})
    assert r.status_code == 422 and r.json()["detail"]["code"] == "bad_type"


def test_iphone_photos_get_a_clear_answer_and_phone_jpgs_work(client):
    heic = b"\x00\x00\x00\x18ftypheic" + b"\x00" * 500
    r = client.post("/api/projects/upload", files={"file": ("a.heic", heic, "image/heic")})
    assert r.json()["detail"]["code"] == "bad_type"
    mpo = encode(house_image(), "MPO", save_all=True, append_images=[house_image()])
    assert client.post("/api/projects/upload", files={"file": ("a.jpg", mpo, "image/jpeg")}).status_code == 201


def test_the_container_installs_what_is_tested():
    folder = accounts.APP_DIR.parent
    wanted = re.findall(r"^([\w-]+)(?:\[\w+\])?==([\w.]+)", (folder / "requirements.txt").read_text(), re.M)
    lock = (folder / "requirements.lock").read_text()
    locked = dict(re.findall(r"^([\w-]+)==([\w.]+)", lock, re.M))
    assert len(wanted) == 15
    assert {n.lower(): v for n, v in wanted}.items() <= locked.items()
    assert all("--hash=sha256:" in part for part in re.split(r"^(?=\w)", lock, flags=re.M) if "==" in part)
