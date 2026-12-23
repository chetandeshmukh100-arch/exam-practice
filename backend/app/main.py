import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from .config import settings
from .db import SessionLocal, engine
from .models import Base, Profile
from .routes_admin import router as admin_router
from .routes_auth import router as auth_router
from .security import hash_password
from .routes_learner import router as learner_router


def init_db() -> None:
    Base.metadata.create_all(engine)
    username = settings.first_admin_username.strip().lower()
    with SessionLocal() as db:
        no_admin = db.scalar(select(Profile).where(Profile.role == "admin")) is None
        if no_admin and not (username and settings.first_admin_password):
            logging.getLogger("uvicorn.error").warning(
                "No admin account exists. Set FIRST_ADMIN_USERNAME and FIRST_ADMIN_PASSWORD "
                "in backend/.env, then run: python -m app.reset_admin")
            return
        if no_admin:
            db.add(Profile(username=username, name="Admin", role="admin", active=True,
                           password_hash=hash_password(settings.first_admin_password)))
            db.commit()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Selective Practice API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_methods=["GET", "POST", "PUT", "PATCH"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(auth_router)
app.include_router(learner_router)
app.include_router(admin_router)
