from conftest import auth

KID = auth("kid")
SIB = auth("sib")
ADMIN = auth("mum")


def start(client, paper_id, headers=KID):
    r = client.post(f"/api/papers/{paper_id}/start", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["attempt_id"]


def state(client, aid, headers=KID):
    return client.get(f"/api/attempts/{aid}", headers=headers)


def test_learner_sees_only_assigned_papers(client, paper_id):
    assert [p["id"] for p in client.get("/api/papers", headers=KID).json()] == [paper_id]
    assert client.get("/api/papers", headers=SIB).json() == []
    assert client.post(f"/api/papers/{paper_id}/start", headers=SIB).status_code == 404


def test_state_never_leaks_answers_or_explanations(client, paper_id):
    aid = start(client, paper_id)
    text = state(client, aid).text
    assert "correct_index" not in text and "explanation" not in text and "Because" not in text
    qs = state(client, aid).json()["questions"]
    assert [q["position"] for q in qs] == [1, 2, 3]
    assert all(set(q) == {"id", "position", "stem", "options", "selected", "flagged", "seconds", "figure_page"}
               for q in qs)


def test_result_blocked_until_finished(client, paper_id):
    aid = start(client, paper_id)
    assert client.get(f"/api/attempts/{aid}/result", headers=KID).status_code == 409
    assert client.get(f"/api/attempts/{aid}/result", headers=ADMIN).status_code == 409


def test_full_flow_scores_and_records(client, paper_id):
    aid = start(client, paper_id)
    qs = state(client, aid).json()["questions"]
    # Q1 right (B=1), Q2 wrong then changed to right, Q3 left blank
    r = client.put(f"/api/attempts/{aid}/answers/{qs[0]['id']}",
                   json={"selected": 1, "seconds_add": 12.5}, headers=KID)
    assert r.status_code == 200
    client.put(f"/api/attempts/{aid}/answers/{qs[1]['id']}", json={"selected": 0}, headers=KID)
    client.put(f"/api/attempts/{aid}/answers/{qs[1]['id']}",
               json={"selected": 1, "flagged": True, "seconds_add": 30}, headers=KID)
    sub = client.post(f"/api/attempts/{aid}/submit", headers=KID).json()
    assert sub == {"status": "submitted", "score": 2}
    res = client.get(f"/api/attempts/{aid}/result", headers=KID).json()
    assert res["score"] == 2 and res["total"] == 3
    q1, q2, q3 = res["questions"]
    assert q1["correct"] and q1["seconds"] == 12.5 and q1["changes"] == 0
    assert q2["correct"] and q2["flagged"] and q2["changes"] == 1 and q2["seconds"] == 30
    assert not q3["correct"] and q3["selected"] is None
    assert q1["explanation"] == "Because 1." and q1["correct_index"] == 1
    # Admin can read it too; sibling cannot
    assert client.get(f"/api/attempts/{aid}/result", headers=ADMIN).status_code == 200
    assert client.get(f"/api/attempts/{aid}/result", headers=SIB).status_code == 404


def test_cannot_touch_another_learners_attempt(client, paper_id):
    aid = start(client, paper_id)
    assert state(client, aid, SIB).status_code == 404
    assert client.post(f"/api/attempts/{aid}/submit", headers=SIB).status_code == 404
    qid = state(client, aid).json()["questions"][0]["id"]
    assert client.put(f"/api/attempts/{aid}/answers/{qid}", json={"selected": 0},
                      headers=SIB).status_code == 404


def test_start_is_idempotent_and_single_attempt(client, paper_id):
    assert start(client, paper_id) == start(client, paper_id)


def test_validation_of_answers(client, paper_id):
    aid = start(client, paper_id)
    qid = state(client, aid).json()["questions"][0]["id"]
    assert client.put(f"/api/attempts/{aid}/answers/{qid}", json={"selected": 4},
                      headers=KID).status_code == 422
    assert client.put(f"/api/attempts/{aid}/answers/{qid}", json={"selected": -1},
                      headers=KID).status_code == 422
    assert client.put(f"/api/attempts/{aid}/answers/99999", json={"selected": 0},
                      headers=KID).status_code == 404
    assert client.put(f"/api/attempts/{aid}/answers/{qid}", json={"seconds_add": -5},
                      headers=KID).status_code == 422


def test_cannot_answer_after_submit(client, paper_id):
    aid = start(client, paper_id)
    qid = state(client, aid).json()["questions"][0]["id"]
    client.post(f"/api/attempts/{aid}/submit", headers=KID)
    assert client.put(f"/api/attempts/{aid}/answers/{qid}", json={"selected": 1},
                      headers=KID).status_code == 409
    # second submit is harmless
    assert client.post(f"/api/attempts/{aid}/submit", headers=KID).json()["status"] == "submitted"


def test_deadline_auto_submits_and_blocks_answers(client, paper_id, clock):
    aid = start(client, paper_id)
    qid = state(client, aid).json()["questions"][0]["id"]
    client.put(f"/api/attempts/{aid}/answers/{qid}", json={"selected": 1}, headers=KID)
    clock.advance(10 * 60 + 1)  # paper is 10 minutes
    r = client.put(f"/api/attempts/{aid}/answers/{qid}", json={"selected": 0}, headers=KID)
    assert r.status_code == 409
    s = state(client, aid).json()
    assert s["status"] == "expired" and s["questions"] == []
    res = client.get(f"/api/attempts/{aid}/result", headers=KID).json()
    assert res["status"] == "expired" and res["score"] == 1
    assert res["seconds_used"] <= 600  # capped at the deadline


def test_late_answer_inside_grace_is_accepted(client, paper_id, clock):
    aid = start(client, paper_id)
    qid = state(client, aid).json()["questions"][0]["id"]
    clock.advance(10 * 60 - 1)
    assert client.put(f"/api/attempts/{aid}/answers/{qid}", json={"selected": 1},
                      headers=KID).status_code == 200


def test_pulled_paper_is_hidden_and_cannot_start(client, paper_id):
    assert client.patch(f"/api/admin/papers/{paper_id}", json={"status": "pulled"},
                        headers=ADMIN).status_code == 200
    assert client.get("/api/papers", headers=KID).json() == []
    assert client.post(f"/api/papers/{paper_id}/start", headers=KID).status_code == 404


def test_admin_attempt_list(client, paper_id):
    aid = start(client, paper_id)
    rows = client.get("/api/admin/attempts", headers=ADMIN).json()
    assert rows[0]["id"] == aid and rows[0]["learner"] == "Kid" and rows[0]["status"] == "in_progress"
