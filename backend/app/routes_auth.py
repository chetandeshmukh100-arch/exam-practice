from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import security
from .db import get_db
from .models import Profile
from .schemas import LoginIn

router = APIRouter(prefix="/api/auth")


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    username = body.username.strip().lower()
    wait = security.throttled(username)
    if wait:
        raise HTTPException(429, f"Too many tries. Wait {wait} seconds.",
                            headers={"Retry-After": str(wait)})
    profile = db.scalar(select(Profile).where(Profile.username == username))
    stored = profile.password_hash if profile else security.DUMMY_HASH
    ok = security.verify_password(body.password, stored)
    if not (ok and profile is not None and profile.active):
        security.record_failure(username)
        raise HTTPException(401, "Wrong username or password")
    security.clear_failures(username)
    return {"token": security.create_token(profile.id),
            "user": {"id": profile.id, "username": profile.username,
                     "name": profile.name, "role": profile.role}}
