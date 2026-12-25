import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas.api import AccountDelete, Login, PasswordChange, Register
from app.services import accounts, auth, limits

router = APIRouter(prefix="/api/auth", tags=["Accounts"])
log = logging.getLogger("uvicorn.error")  # user ids and addresses only, never an email or a password


def user_out(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "guest": u.email is None}


@router.post("/guest", status_code=201, summary="Start working without an account")
def guest(
    request: Request,
    later: BackgroundTasks,
    response: Response,
    db: Session = Depends(get_db),
    user: User | None = Depends(auth.optional_user),
):
    if user is None:
        limits.check(f"guest:{limits.address(request)}", 120, limits.HOUR)
        later.add_task(accounts.forget_old_guests)
        user = User(name="Guest")
        db.add(user)
        db.flush()
        auth.start_session(db, user, request, response)
    return user_out(user)


@router.post("/register", status_code=201, summary="Create an account. A guest keeps their projects")
def register(
    body: Register,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: User | None = Depends(auth.optional_user),
):
    limits.check(f"register:{limits.address(request)}", 20, limits.HOUR)
    if db.scalar(select(User).filter_by(email=body.email)):
        raise HTTPException(409, "An account with this email already exists. Sign in instead.")
    if user is None or user.email:
        user = User()
        db.add(user)
    user.name, user.email, user.password_hash = body.name, body.email, auth.hash_password(body.password)
    try:
        db.flush()
    except IntegrityError as e:  # a double click: the same email arrived twice at once
        db.rollback()
        raise HTTPException(409, "An account with this email already exists. Sign in instead.") from e
    auth.start_session(db, user, request, response)
    log.info("Account created: %s from %s", user.id, limits.address(request))
    return user_out(user)


@router.post("/login", summary="Sign in. Projects made as a guest move into the account")
def login(
    body: Login,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    current: User | None = Depends(auth.optional_user),
):
    limits.check_login(request, body.email)
    user = db.scalar(select(User).filter_by(email=body.email))
    if not auth.verify_password(body.password, user.password_hash if user else None):
        log.warning("Sign-in failed: %s from %s", user.id if user else "unknown account", limits.address(request))
        raise HTTPException(401, "Email or password is incorrect.")
    limits.login_worked(request, body.email)
    if auth.needs_new_hash(user.password_hash):
        user.password_hash = auth.hash_password(body.password)
    if current and current.email is None:
        auth.adopt_guest(db, current, user)
    auth.start_session(db, user, request, response)
    return user_out(user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    auth.end_session(db, request, response)


@router.get("/me", summary="Current user, or null")
def me(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: User | None = Depends(auth.optional_user),
):
    if user is None:
        return None
    auth.renew_session(db, request, response)
    return user_out(user)


def _check_password(db: Session, request: Request, user: User, password: str) -> None:
    """Counts like a sign-in, so an open browser cannot be used to guess the password either."""
    limits.check_login(request, user.email)
    if not auth.verify_password(password, user.password_hash):
        log.warning("Wrong password for a change: %s from %s", user.id, limits.address(request))
        raise HTTPException(403, "The current password is incorrect.")
    limits.login_worked(request, user.email)


@router.put("/password", status_code=204, summary="Change the password. Other devices are signed out")
def change_password(
    body: PasswordChange,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(auth.current_user),
):
    if user.email is None:
        raise HTTPException(409, "Create an account first.")
    _check_password(db, request, user, body.current)
    user.password_hash = auth.hash_password(body.new)
    auth.end_all_sessions(db, user)
    auth.start_session(db, user, request, response)
    log.info("Password changed: %s from %s", user.id, limits.address(request))


@router.post("/logout-others", status_code=204, summary="Sign out on every other device")
def logout_others(
    request: Request, response: Response, db: Session = Depends(get_db), user: User = Depends(auth.current_user)
):
    auth.end_all_sessions(db, user)
    auth.start_session(db, user, request, response)


@router.post("/delete-account", status_code=204, summary="Delete the user and everything they stored")
def delete_account(
    body: AccountDelete,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(auth.current_user),
):
    if user.email:
        _check_password(db, request, user, body.password)
    log.info("Account deleted: %s from %s", user.id, limits.address(request))
    accounts.remove(db, user)
    auth.forget_cookie(response)
