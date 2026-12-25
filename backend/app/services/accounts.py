"""Deleting accounts and forgotten guests, with everything that belongs to them, and refusing well-known passwords."""

import hashlib
import logging
import threading
import time
from datetime import timedelta
from functools import lru_cache

from sqlalchemy import delete, exists, select
from sqlalchemy.orm import Session

from app.config import APP_DIR, get_settings
from app.database import SessionLocal
from app.models import AuthSession, Project, User
from app.services import workflow
from app.services.auth import now

log = logging.getLogger("uvicorn.error")
_DAY = 86400
_last_run = -_DAY
_lock = threading.Lock()


def remove(db: Session, user: User) -> None:
    """The user with all projects, photos, pictures, reports, materials and sessions. This cannot be undone."""
    projects = list(db.scalars(select(Project).filter_by(user_id=user.id)))
    for project in projects:
        workflow.delete_project_files(project)
    db.execute(delete(User).where(User.id == user.id))  # the database removes everything that hangs off the user
    db.commit()


def forget_old_guests() -> int:
    """Off unless GUEST_DAYS is set. Runs once a day at most. Guests who can still open their work are left alone."""
    global _last_run
    days = get_settings().guest_days
    with _lock:
        if days <= 0 or time.monotonic() - _last_run < _DAY:
            return 0
        _last_run = time.monotonic()
    signed_in = exists().where(AuthSession.user_id == User.id, AuthSession.expires_at > now())
    old = User.created_at < now() - timedelta(days=days)
    with SessionLocal() as db:
        guests = list(db.scalars(select(User).where(User.email.is_(None), old, ~signed_in)))
        for guest in guests:
            try:
                remove(db, guest)
            except OSError:  # a file is in use: the next run tries again
                db.rollback()
                log.exception("Could not delete guest %s", guest.id)
    if guests:
        log.info("Deleted %d guests who did not come back", len(guests))
    return len(guests)


@lru_cache(maxsize=1)
def _common() -> frozenset[str]:
    # The 10,000 most common passwords (SecLists, MIT), those with 8 letters or more. Hashed, because many are rude
    return frozenset((APP_DIR / "data" / "common_passwords.txt").read_text(encoding="ascii").split())


def is_common(password: str) -> bool:
    return len(set(password)) < 3 or hashlib.sha256(password.lower().encode()).hexdigest()[:16] in _common()
