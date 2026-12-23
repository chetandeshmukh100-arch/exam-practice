import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, select, text

from .config import settings
from .db import SessionLocal, engine
from .models import Base, Profile
from .routes_admin import router as admin_router
from .routes_auth import router as auth_router
from .security import hash_password
from .routes_learner import router as learner_router


def add_missing_columns() -> None:
    """Tiny migration: databases made by an earlier version get the new columns (data is kept)."""
    cols = {c["name"] for c in inspect(engine).get_columns("papers")}
    with engine.begin() as conn:
        if "kind" not in cols:
            conn.execute(text("ALTER TABLE papers ADD COLUMN kind VARCHAR(10) NOT NULL DEFAULT 'questions'"))
        if "page_count" not in cols:
            conn.execute(text("ALTER TABLE papers ADD COLUMN page_count INTEGER NOT NULL DEFAULT 0"))


def init_db() -> None:
    Base.metadata.create_all(engine)
    add_missing_columns()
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
