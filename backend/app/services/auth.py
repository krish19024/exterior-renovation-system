"""Accounts and sessions. Passwords use scrypt; only a hash of each session token is stored."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.models import AuthSession, Material, Project, User

COOKIE = "facade_session"


def now() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


# How often scrypt repeats its work. 5 is what OWASP asks for with this amount of memory (16 MB)
_ROUNDS = 5


def _scrypt(password: str, salt: bytes, rounds: int) -> bytes:
    return hashlib.scrypt(password.encode(), salt=salt, n=2**14, r=8, p=rounds)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    return f"{_ROUNDS}${salt.hex()}${_scrypt(password, salt, _ROUNDS).hex()}"


def needs_new_hash(stored: str) -> bool:
    """Accounts made before the rounds were raised have no number in front."""
    return not stored.startswith(f"{_ROUNDS}$")


_DUMMY = hash_password("not a real password")


def verify_password(password: str, stored: str | None) -> bool:
    # Same work for unknown accounts, so timing does not reveal which emails exist
    *rounds, salt, digest = (stored or _DUMMY).split("$")
    made = _scrypt(password, bytes.fromhex(salt), int(rounds[0]) if rounds else 1)
    ok = hmac.compare_digest(made, bytes.fromhex(digest))
    return ok and stored is not None


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(db: Session, user: User, request: Request, response: Response) -> None:
    """Always a new token. The one this browser had stops working, so nobody else can still be holding it."""
    s = get_settings()
    if old := request.cookies.get(COOKIE):
        db.execute(delete(AuthSession).where(AuthSession.token_hash == _token_hash(old)))
    token = secrets.token_urlsafe(32)
    db.execute(delete(AuthSession).where(AuthSession.expires_at < now()))
    db.add(
        AuthSession(token_hash=_token_hash(token), user_id=user.id, expires_at=now() + timedelta(days=s.session_days))
    )
    db.commit()
    _set_cookie(request, response, token)


def _set_cookie(request: Request, response: Response, token: str) -> None:
    s = get_settings()
    # SameSite=Lax keeps other sites from sending the cookie with POST, PUT or DELETE
    response.set_cookie(
        COOKIE,
        token,
        max_age=s.session_days * 86400,
        httponly=True,
        samesite="lax",
        secure=s.cookie_secure or request.url.scheme == "https",
    )


def adopt_guest(db: Session, guest: User, account: User) -> None:
    """Move a guest's work into the account they just signed in to, so nothing is lost."""
    db.execute(update(Project).where(Project.user_id == guest.id).values(user_id=account.id))
    db.execute(update(Material).where(Material.owner_id == guest.id).values(owner_id=account.id))
    db.execute(delete(User).where(User.id == guest.id))


def renew_session(db: Session, request: Request, response: Response) -> None:
    """Whoever keeps coming back stays signed in. Otherwise a guest would lose every project after 30 days."""
    s = get_settings()
    token = request.cookies.get(COOKIE)
    session = db.get(AuthSession, _token_hash(token)) if token else None
    if session and now() < session.expires_at < now() + timedelta(days=s.session_days / 2):
        session.expires_at = now() + timedelta(days=s.session_days)
        db.commit()
        _set_cookie(request, response, token)


def end_all_sessions(db: Session, user: User) -> None:
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))


def end_session(db: Session, request: Request, response: Response) -> None:
    if token := request.cookies.get(COOKIE):
        db.execute(delete(AuthSession).where(AuthSession.token_hash == _token_hash(token)))
        db.commit()
    forget_cookie(response)


def forget_cookie(response: Response) -> None:
    response.delete_cookie(COOKIE)


def optional_user(request: Request, db: Session = Depends(get_db)) -> User | None:
    token = request.cookies.get(COOKIE)
    session = db.get(AuthSession, _token_hash(token)) if token else None
    if session is None or session.expires_at < now():
        return None
    return db.get(User, session.user_id)


def current_user(user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise HTTPException(
            401, "Your session has ended. Reload the page to continue, and sign in again if you have an account."
        )
    return user
