import copy

from conftest import auth, sample_paper

ADMIN = auth("mum")


def test_add_and_duplicate_profile(client):
    body = {"username": "NewKid", "name": "New", "role": "learner", "password": "secret99"}
    r = client.post("/api/admin/profiles", json=body, headers=ADMIN)
    assert r.status_code == 201 and r.json()["username"] == "newkid"
    assert "password" not in r.text and "hash" not in r.text
    assert client.post("/api/admin/profiles", json=body, headers=ADMIN).status_code == 409
    # the new account can sign in with the password the admin chose
    login = client.post("/api/auth/login", json={"username": "NEWKID", "password": "secret99"})
    assert login.status_code == 200 and login.json()["user"]["role"] == "learner"


def test_profile_input_rules(client):
    for bad in [{"username": "ab", "password": "secret99"},          # too short
                {"username": "has space", "password": "secret99"},   # bad characters
                {"username": "okname", "password": "12345"}]:        # password too short
        r = client.post("/api/admin/profiles", json={"role": "learner", **bad}, headers=ADMIN)
        assert r.status_code == 422, bad


def test_admin_can_reset_password(client):
    kid = [p for p in client.get("/api/admin/profiles", headers=ADMIN).json() if p["username"] == "kid"][0]
    assert client.patch(f"/api/admin/profiles/{kid['id']}", json={"password": "newpass1"},
                        headers=ADMIN).status_code == 200
    assert client.post("/api/auth/login", json={"username": "kid", "password": "pass1234"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "kid", "password": "newpass1"}).status_code == 200


def test_cannot_deactivate_last_active_admin(client):
    ps = {p["username"]: p["id"] for p in client.get("/api/admin/profiles", headers=ADMIN).json()}
    assert client.patch(f"/api/admin/profiles/{ps['dad']}", json={"active": False},
                        headers=ADMIN).status_code == 200
    r = client.patch(f"/api/admin/profiles/{ps['mum']}", json={"active": False},
                     headers=ADMIN)
    assert r.status_code == 409


def bad(**changes):
    p = copy.deepcopy(sample_paper())
    p["questions"][0].update(changes)
    return p


def test_import_validation(client):
    for changes in [
        {"options": ["a", "b", "c"]},            # wrong count
        {"options": ["a", "a", "b", "c"]},       # duplicates
        {"options": ["a", "b", "c", ""]},        # empty
        {"answer": "E"},                         # outside A-D
        {"explanation": ""},                     # no explanation
        {"stem": ""},
    ]:
        r = client.post("/api/admin/papers/import", json=bad(**changes), headers=ADMIN)
        assert r.status_code == 422, changes
    empty = sample_paper(); empty["questions"] = []
    assert client.post("/api/admin/papers/import", json=empty, headers=ADMIN).status_code == 422


def test_assign_rejects_admin_or_unknown(client, paper_id):
    ps = {p["username"]: p["id"] for p in client.get("/api/admin/profiles", headers=ADMIN).json()}
    assert client.post(f"/api/admin/papers/{paper_id}/assign",
                       json={"learner_ids": [ps["dad"]]}, headers=ADMIN).status_code == 422
    assert client.post(f"/api/admin/papers/{paper_id}/assign",
                       json={"learner_ids": [9999]}, headers=ADMIN).status_code == 422
