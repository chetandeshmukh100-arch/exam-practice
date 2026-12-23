import os
import time

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret-1234"
os.environ["FIRST_ADMIN_USERNAME"] = ""
os.environ["FIRST_ADMIN_PASSWORD"] = ""
os.environ["GENERATOR_AUTORUN"] = "false"  # tests must never start the real script

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app import security, timeutil  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, Profile  # noqa: E402

PASSWORD = "pass1234"
_HASH = security.hash_password(PASSWORD)


SEEDED = {"mum": 1, "dad": 2, "kid": 3, "sib": 4}  # ids from the fresh_db fixture below


def auth(username: str) -> dict:
    """Authorization header for a seeded user (token made the same way as login)."""
    return {"Authorization": f"Bearer {security.create_token(SEEDED[username])}"}


@pytest.fixture(autouse=True)
def fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    security._failures.clear()
    with SessionLocal() as db:
        db.add_all([
            Profile(username="mum", name="Mum", role="admin", password_hash=_HASH),
            Profile(username="dad", name="Dad", role="admin", password_hash=_HASH),
            Profile(username="kid", name="Kid", role="learner", password_hash=_HASH),
            Profile(username="sib", name="Sib", role="learner", password_hash=_HASH),
        ])
        db.commit()
    yield


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def clock(monkeypatch):
    """A movable clock. clock.advance(seconds) moves server time forward."""
    class Clock:
        offset = 0.0
        def advance(self, seconds): self.offset += seconds
    c = Clock()
    real = timeutil.now
    from datetime import timedelta
    monkeypatch.setattr(timeutil, "now", lambda: real() + timedelta(seconds=c.offset))
    return c


def sample_paper(n=3, minutes=10):
    qs = []
    for i in range(n):
        qs.append({"stem": f"Question {i + 1}?", "options": ["w", "x", "y", "z"],
                   "answer": "B", "explanation": f"Because {i + 1}.", "topic": "number"})
    return {"title": "Test paper", "exam": "selective", "section": "maths",
            "minutes": minutes, "questions": qs}


@pytest.fixture
def paper_id(client):
    r = client.post("/api/admin/papers/import", json=sample_paper(), headers=auth("mum"))
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    learner = [p for p in client.get("/api/admin/profiles", headers=auth("mum")).json()
               if p["username"] == "kid"][0]["id"]
    r = client.post(f"/api/admin/papers/{pid}/assign", json={"learner_ids": [learner]},
                    headers=auth("mum"))
    assert r.status_code == 200, r.text
    return pid
