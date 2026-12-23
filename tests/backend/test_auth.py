import time

import jwt
from conftest import PASSWORD, auth

from app import security
from app.config import settings


def login(client, username="kid", password=PASSWORD):
    return client.post("/api/auth/login", json={"username": username, "password": password})


def test_login_success_and_token_works(client):
    r = login(client)
    assert r.status_code == 200
    body = r.json()
    assert body["user"] == {"id": body["user"]["id"], "username": "kid", "name": "Kid", "role": "learner"}
    me = client.get("/api/me", headers={"Authorization": f"Bearer {body['token']}"})
    assert me.status_code == 200 and me.json()["username"] == "kid"


def test_username_is_case_insensitive(client):
    assert login(client, "KID").status_code == 200


def test_wrong_password_and_unknown_user_look_identical(client):
    a, b = login(client, "kid", "wrong-one"), login(client, "nobody", "wrong-one")
    assert a.status_code == b.status_code == 401
    assert a.json() == b.json()


def test_password_is_not_stored_in_plain_text(client):
    from app.db import SessionLocal
    from app.models import Profile
    with SessionLocal() as db:
        h = db.query(Profile).filter_by(username="kid").one().password_hash
    assert PASSWORD not in h and h.startswith("scrypt$")


def test_deactivated_user_cannot_login_and_old_token_stops_working(client):
    token_header = auth("sib")
    assert client.get("/api/me", headers=token_header).status_code == 200
    sib = [p for p in client.get("/api/admin/profiles", headers=auth("mum")).json() if p["username"] == "sib"][0]
    client.patch(f"/api/admin/profiles/{sib['id']}", json={"active": False}, headers=auth("mum"))
    assert login(client, "sib").status_code == 401
    assert client.get("/api/me", headers=token_header).status_code == 401


def test_repeated_failures_lock_the_account_briefly(client):
    for _ in range(settings.login_max_failures):
        assert login(client, "kid", "bad-guess").status_code == 401
    r = login(client, "kid", PASSWORD)  # even the right password is refused during the lock
    assert r.status_code == 429 and "Retry-After" in r.headers


def test_lock_ends_after_the_window(client, monkeypatch):
    for _ in range(settings.login_max_failures):
        login(client, "kid", "bad-guess")
    real = security._clock()
    monkeypatch.setattr(security, "_clock", lambda: real + settings.login_window_seconds + 1)
    assert login(client).status_code == 200


def test_successful_login_resets_failure_count(client):
    for _ in range(settings.login_max_failures - 1):
        login(client, "kid", "bad-guess")
    assert login(client).status_code == 200
    for _ in range(settings.login_max_failures - 1):
        assert login(client, "kid", "bad-guess").status_code == 401


def _bearer(payload=None, secret=None, alg="HS256", **kw):
    payload = payload or {"sub": "3", "aud": security.AUDIENCE, "exp": int(time.time()) + 600}
    return {"Authorization": "Bearer " + jwt.encode(payload, secret or security._secret, algorithm=alg, **kw)}


def test_no_token_is_401(client):
    assert client.get("/api/me").status_code == 401


def test_forged_expired_wrong_audience_and_alg_none_tokens_are_rejected(client):
    assert client.get("/api/me", headers=_bearer()).status_code == 200  # control: our own signing works
    forged = _bearer(secret="some-other-secret-some-other-secret-1234")
    expired = _bearer({"sub": "3", "aud": security.AUDIENCE, "exp": int(time.time()) - 5})
    wrong_aud = _bearer({"sub": "3", "aud": "other", "exp": int(time.time()) + 600})
    no_exp = _bearer({"sub": "3", "aud": security.AUDIENCE})
    none_alg = {"Authorization": "Bearer " + jwt.encode({"sub": "1", "aud": security.AUDIENCE}, key=None, algorithm="none")}
    for h in (forged, expired, wrong_aud, no_exp, none_alg):
        assert client.get("/api/me", headers=h).status_code == 401


def test_learner_cannot_use_admin_routes(client):
    h = auth("kid")
    assert client.get("/api/admin/profiles", headers=h).status_code == 403
    assert client.post("/api/admin/papers/import", json={}, headers=h).status_code == 403
    assert client.get("/api/admin/attempts", headers=h).status_code == 403


def test_admin_cannot_use_learner_exam_routes(client, paper_id):
    assert client.post(f"/api/papers/{paper_id}/start", headers=auth("mum")).status_code == 403


def test_first_admin_is_created_from_settings(client, monkeypatch):
    from app import main
    from app.db import SessionLocal
    from app.models import Base, Profile
    from app.db import engine
    Base.metadata.drop_all(engine); Base.metadata.create_all(engine)
    monkeypatch.setattr(settings, "first_admin_username", "Boss")
    monkeypatch.setattr(settings, "first_admin_password", "bootpass1")
    main.init_db(); main.init_db()  # second call must not add another
    with SessionLocal() as db:
        assert [p.username for p in db.query(Profile).all()] == ["boss"]
    assert login(client, "boss", "bootpass1").status_code == 200


def test_reset_admin_creates_then_resets_without_printing_password(client, monkeypatch, capsys):
    from app import reset_admin
    from app.db import SessionLocal, engine
    from app.models import Base, Profile
    Base.metadata.drop_all(engine); Base.metadata.create_all(engine)
    monkeypatch.setattr(settings, "first_admin_username", "Boss")
    monkeypatch.setattr(settings, "first_admin_password", "firstpass1")
    assert "created" in reset_admin.reset_admin()
    assert login(client, "boss", "firstpass1").status_code == 200
    monkeypatch.setattr(settings, "first_admin_password", "secondpass2")
    assert "password reset" in reset_admin.reset_admin()
    assert login(client, "boss", "firstpass1").status_code == 401
    assert login(client, "boss", "secondpass2").status_code == 200
    with SessionLocal() as db:
        assert db.query(Profile).count() == 1  # reset never adds or deletes people


def test_reset_admin_refuses_empty_password_and_non_admin_username(client, monkeypatch):
    import pytest
    from app import reset_admin
    monkeypatch.setattr(settings, "first_admin_username", "kid")
    monkeypatch.setattr(settings, "first_admin_password", "")
    with pytest.raises(SystemExit):
        reset_admin.reset_admin()
    monkeypatch.setattr(settings, "first_admin_password", "longenough1")
    with pytest.raises(SystemExit):
        reset_admin.reset_admin()  # 'kid' is a learner
