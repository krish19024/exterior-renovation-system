from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import User
from app.schemas.api import Login, Register
from app.services import auth

router = APIRouter(prefix="/api/auth", tags=["Accounts"])


def user_out(u: User) -> dict:
    return {"id": u.id, "name": u.name, "email": u.email, "guest": u.email is None}


@router.post("/guest", status_code=201, summary="Start working without an account")
def guest(response: Response, db: Session = Depends(get_db), user: User | None = Depends(auth.optional_user)):
    if user is None:
        user = User(name="Guest")
        db.add(user)
        db.flush()
        auth.start_session(db, user, response)
    return user_out(user)


@router.post("/register", status_code=201, summary="Create an account. A guest keeps their projects")
def register(
    body: Register, response: Response, db: Session = Depends(get_db), user: User | None = Depends(auth.optional_user)
):
    if db.scalar(select(User).filter_by(email=body.email)):
        raise HTTPException(409, "An account with this email already exists. Sign in instead.")
    if user is None or user.email:
        user = User()
        db.add(user)
    user.name, user.email, user.password_hash = body.name, body.email, auth.hash_password(body.password)
    db.flush()
    auth.start_session(db, user, response)
    return user_out(user)


@router.post("/login", summary="Sign in. Projects made as a guest move into the account")
def login(
    body: Login, response: Response, db: Session = Depends(get_db), current: User | None = Depends(auth.optional_user)
):
    user = db.scalar(select(User).filter_by(email=body.email))
    if not auth.verify_password(body.password, user.password_hash if user else None):
        raise HTTPException(401, "Email or password is incorrect.")
    if current and current.email is None:
        auth.adopt_guest(db, current, user)
    auth.start_session(db, user, response)
    return user_out(user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: Session = Depends(get_db)):
    auth.end_session(db, request, response)


@router.get("/me", summary="Current user, or null")
def me(user: User | None = Depends(auth.optional_user)):
    return user_out(user) if user else None
