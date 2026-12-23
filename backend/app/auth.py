from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .db import get_db
from .models import Profile
from .security import decode_token

_bearer = HTTPBearer(auto_error=False)


def current_profile(creds: HTTPAuthorizationCredentials | None = Depends(_bearer),
                    db: Session = Depends(get_db)) -> Profile:
    if creds is None:
        raise HTTPException(401, "Not signed in")
    profile_id = decode_token(creds.credentials)
    if profile_id is None:
        raise HTTPException(401, "Please sign in again")
    profile = db.get(Profile, profile_id)
    # Looked up on every request, so deactivating someone takes effect immediately.
    if profile is None or not profile.active:
        raise HTTPException(401, "Please sign in again")
    return profile


def require_admin(p: Profile = Depends(current_profile)) -> Profile:
    if p.role != "admin":
        raise HTTPException(403, "Admins only")
    return p


def require_learner(p: Profile = Depends(current_profile)) -> Profile:
    if p.role != "learner":
        raise HTTPException(403, "Learners only")
    return p
