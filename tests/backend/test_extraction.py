import io

import pytest
from conftest import auth
from PIL import Image

from app.config import settings

ADMIN, KID, SIB = auth("mum"), auth("kid"), auth("sib")
GEN = {"X-Generator-Key": "gen-key-for-tests"}


@pytest.fixture(autouse=True)
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))
    monkeypatch.setattr(settings, "generator_api_key", "gen-key-for-tests")


def png():
    out = io.BytesIO()
    Image.new("RGB", (300, 400), "white").save(out, "PNG")
    return out.getvalue()


def make_scanned(client, key="BADC", pages=3):
    files = [("files", (f"p{i}.png", io.BytesIO(png()), "image/png")) for i in range(pages)]
    r = client.post("/api/admin/papers/upload", headers=ADMIN, files=files,
                    data={"title": "Scan", "section": "maths", "minutes": "10",
                          "question_count": str(len(key)), "answer_key": key})
    assert r.status_code == 201, r.text
    return r.json()["id"]


def ai_result(n=4, **over):
    qs = [{"number": i, "stem": f"What is {i} + {i}?", "options": [str(i), str(2 * i), str(3 * i), str(4 * i)],
           "ai_answer": "B", "blind_answer": "B", "page": 1, "has_diagram": False, "topic": "number",
           "difficulty": 2, "explanation": f"{i} + {i} = {2 * i}."} for i in range(1, n + 1)]
    return {"questions": qs, **over}


def run_extraction(client, pid, result=None):
    assert client.post(f"/api/admin/papers/{pid}/extract", headers=ADMIN).status_code == 200
    assert client.post(f"/api/generator/jobs/{pid}/claim", headers=GEN).status_code == 200
    r = client.post(f"/api/generator/jobs/{pid}/result", json=result or ai_result(), headers=GEN)
    assert r.status_code == 200, r.text


def approve_body(client, pid, **over):
    items = client.get(f"/api/admin/papers/{pid}/extraction", headers=ADMIN).json()["items"]
    qs = [{"position": i["position"], "stem": i["stem"] or "typed by hand", "options": i["options"],
           "answer": "ABCD"[i["admin_answer"]], "explanation": i["explanation"] or "because",
           "topic": i["topic"], "difficulty": i["difficulty"], "figure_page": None} for i in items]
    return {"questions": qs, **over}


def assign_kid(client, pid):
    kid = [p for p in client.get("/api/admin/profiles", headers=ADMIN).json() if p["username"] == "kid"][0]
    client.post(f"/api/admin/papers/{pid}/assign", json={"learner_ids": [kid["id"]]}, headers=ADMIN)


# ---- generator access ----
def test_generator_endpoints_need_the_key(client, monkeypatch):
    assert client.get("/api/generator/jobs").status_code == 401
    assert client.get("/api/generator/jobs", headers={"X-Generator-Key": "wrong"}).status_code == 401
    assert client.get("/api/generator/jobs", headers=KID).status_code == 401   # a learner's login is not a key
    assert client.get("/api/generator/jobs", headers=ADMIN).status_code == 401  # nor an admin's
    assert client.get("/api/generator/jobs", headers=GEN).status_code == 200
    monkeypatch.setattr(settings, "generator_api_key", "")
    assert client.get("/api/generator/jobs", headers={"X-Generator-Key": ""}).status_code == 503


def test_learner_cannot_request_or_view_extraction(client):
    pid = make_scanned(client)
    assert client.post(f"/api/admin/papers/{pid}/extract", headers=KID).status_code == 403
    assert client.get(f"/api/admin/papers/{pid}/extraction", headers=KID).status_code == 403
    assert client.post(f"/api/admin/papers/{pid}/extraction/approve", json={}, headers=KID).status_code == 403


# ---- job lifecycle ----
def test_job_flow_and_single_claim(client):
    pid = make_scanned(client)
    assert client.get("/api/generator/jobs", headers=GEN).json() == []         # nothing queued yet
    client.post(f"/api/admin/papers/{pid}/extract", headers=ADMIN)
    jobs = client.get("/api/generator/jobs", headers=GEN).json()
    assert jobs == [{"id": pid, "title": "Scan", "page_count": 3, "question_count": 4, "options": 4}]
    assert client.get(f"/api/generator/jobs/{pid}/pages/1", headers=GEN).status_code == 409  # not claimed
    assert client.post(f"/api/generator/jobs/{pid}/claim", headers=GEN).status_code == 200
    assert client.post(f"/api/generator/jobs/{pid}/claim", headers=GEN).status_code == 409   # only once
    assert client.get(f"/api/generator/jobs/{pid}/pages/3", headers=GEN).headers["content-type"] == "image/jpeg"
    assert client.get(f"/api/generator/jobs/{pid}/pages/4", headers=GEN).status_code == 404
    assert client.get("/api/admin/papers", headers=ADMIN).json()[0]["extract_status"] == "extracting"


def test_failure_is_shown_and_can_be_retried(client):
    pid = make_scanned(client)
    client.post(f"/api/admin/papers/{pid}/extract", headers=ADMIN)
    client.post(f"/api/generator/jobs/{pid}/claim", headers=GEN)
    assert client.post(f"/api/generator/jobs/{pid}/fail", json={"reason": "page 2 unreadable"}, headers=GEN).status_code == 200
    ex = client.get(f"/api/admin/papers/{pid}/extraction", headers=ADMIN).json()
    assert ex["status"] == "failed" and ex["error"] == "page 2 unreadable"
    assert client.post(f"/api/admin/papers/{pid}/extract", headers=ADMIN).status_code == 200
    assert client.get(f"/api/admin/papers/{pid}/extraction", headers=ADMIN).json()["error"] == ""


def test_cannot_extract_while_running_or_a_normal_paper(client):
    pid = make_scanned(client)
    client.post(f"/api/admin/papers/{pid}/extract", headers=ADMIN)
    client.post(f"/api/generator/jobs/{pid}/claim", headers=GEN)
    assert client.post(f"/api/admin/papers/{pid}/extract", headers=ADMIN).status_code == 409
    from conftest import sample_paper
    qid = client.post("/api/admin/papers/import", json=sample_paper(), headers=ADMIN).json()["id"]
    assert client.post(f"/api/admin/papers/{qid}/extract", headers=ADMIN).status_code == 404


# ---- results and review ----
def test_review_shows_ai_and_admin_answers_side_by_side(client):
    pid = make_scanned(client, key="BADC")
    res = ai_result()
    res["questions"][2]["ai_answer"] = "C"   # disagrees with the admin's key (D)
    run_extraction(client, pid, res)
    ex = client.get(f"/api/admin/papers/{pid}/extraction", headers=ADMIN).json()
    assert ex["status"] == "needs_review" and ex["question_count"] == 4
    q3 = ex["items"][2]
    assert q3["admin_answer"] == 3 and q3["ai_answer"] == 2 and q3["blind_answer"] == 1
    assert ex["items"][0]["stem"] == "What is 1 + 1?"


def test_missing_duplicate_and_extra_questions(client):
    pid = make_scanned(client, key="BADC")
    res = ai_result(5)                      # AI found 5, paper has 4
    res["questions"] = [q for q in res["questions"] if q["number"] != 2]   # ...but missed number 2
    dup = dict(res["questions"][0]); dup["stem"] = "DUPLICATE"
    res["questions"].append(dup)
    run_extraction(client, pid, res)
    ex = client.get(f"/api/admin/papers/{pid}/extraction", headers=ADMIN).json()
    assert [i["found"] for i in ex["items"]] == [True, False, True, True]
    assert ex["items"][0]["stem"] == "What is 1 + 1?"   # first of the duplicates wins
    assert ex["extra_numbers"] == [5]
    assert "Not found" in ex["items"][1]["notes"]


def test_result_rejected_unless_claimed(client):
    pid = make_scanned(client)
    assert client.post(f"/api/generator/jobs/{pid}/result", json=ai_result(), headers=GEN).status_code == 409


def test_result_input_limits(client):
    pid = make_scanned(client)
    client.post(f"/api/admin/papers/{pid}/extract", headers=ADMIN)
    client.post(f"/api/generator/jobs/{pid}/claim", headers=GEN)
    bad = ai_result(); bad["questions"][0]["options"] = ["a"] * 7
    assert client.post(f"/api/generator/jobs/{pid}/result", json=bad, headers=GEN).status_code == 422
    bad = ai_result(); bad["questions"][0]["stem"] = "x" * 5000
    assert client.post(f"/api/generator/jobs/{pid}/result", json=bad, headers=GEN).status_code == 422


# ---- approval ----
def test_approve_turns_the_scan_into_text_questions(client):
    pid = make_scanned(client, key="BADC")
    run_extraction(client, pid)
    assign_kid(client, pid)
    body = approve_body(client, pid)
    assert client.post(f"/api/admin/papers/{pid}/extraction/approve", json=body, headers=ADMIN).status_code == 200
    row = client.get("/api/admin/papers", headers=ADMIN).json()[0]
    assert row["kind"] == "questions" and row["extract_status"] == "approved"
    aid = client.post(f"/api/papers/{pid}/start", headers=KID).json()["attempt_id"]
    s = client.get(f"/api/attempts/{aid}", headers=KID).json()
    assert s["paper"]["kind"] == "questions"
    assert s["questions"][0]["stem"] == "What is 1 + 1?" and s["questions"][0]["options"] == ["1", "2", "3", "4"]
    assert "explanation" not in client.get(f"/api/attempts/{aid}", headers=KID).text
    # The admin's typed key stays the truth: Q3 key is D even though the AI said B.
    for q, pick in zip(s["questions"], [1, 0, 3, 2]):
        client.put(f"/api/attempts/{aid}/answers/{q['id']}", json={"selected": pick}, headers=KID)
    assert client.post(f"/api/attempts/{aid}/submit", headers=KID).json()["score"] == 4
    res = client.get(f"/api/attempts/{aid}/result", headers=KID).json()
    assert res["questions"][3]["explanation"] == "4 + 4 = 8."


def test_admin_can_change_the_answer_while_approving(client):
    pid = make_scanned(client, key="BADC")
    run_extraction(client, pid)
    body = approve_body(client, pid)
    body["questions"][0]["answer"] = "C"
    client.post(f"/api/admin/papers/{pid}/extraction/approve", json=body, headers=ADMIN)
    assign_kid(client, pid)
    aid = client.post(f"/api/papers/{pid}/start", headers=KID).json()["attempt_id"]
    client.post(f"/api/attempts/{aid}/submit", headers=KID)
    assert client.get(f"/api/attempts/{aid}/result", headers=KID).json()["questions"][0]["correct_index"] == 2


def test_approve_validation(client):
    pid = make_scanned(client, key="BADC")
    run_extraction(client, pid)
    url = f"/api/admin/papers/{pid}/extraction/approve"
    ok = approve_body(client, pid)
    short = {"questions": ok["questions"][:3]}
    assert client.post(url, json=short, headers=ADMIN).status_code == 422          # a question missing
    dup = {"questions": ok["questions"][:3] + [ok["questions"][0]]}
    assert client.post(url, json=dup, headers=ADMIN).status_code == 422            # a question twice
    for change in [{"stem": ""}, {"explanation": ""}, {"answer": "E"}, {"options": ["a", "a", "b", "c"]},
                   {"options": ["a"]}, {"options": ["a", "b", "c", ""]}]:
        bad = approve_body(client, pid); bad["questions"][1].update(change)
        assert client.post(url, json=bad, headers=ADMIN).status_code == 422, change
    fig = approve_body(client, pid); fig["questions"][0]["figure_page"] = 9
    assert client.post(url, json=fig, headers=ADMIN).status_code == 422             # page does not exist
    assert client.get("/api/admin/papers", headers=ADMIN).json()[0]["kind"] == "pages"  # nothing changed


def test_approve_needs_something_to_approve_and_only_once(client):
    pid = make_scanned(client)
    url = f"/api/admin/papers/{pid}/extraction/approve"
    assert client.post(url, json=approve_body(client, pid), headers=ADMIN).status_code in (409, 422)
    run_extraction(client, pid)
    body = approve_body(client, pid)
    assert client.post(url, json=body, headers=ADMIN).status_code == 200
    assert client.post(url, json=body, headers=ADMIN).status_code == 409


def test_approve_blocked_while_someone_is_sitting_the_paper(client):
    pid = make_scanned(client)
    run_extraction(client, pid)
    assign_kid(client, pid)
    client.post(f"/api/papers/{pid}/start", headers=KID)
    r = client.post(f"/api/admin/papers/{pid}/extraction/approve", json=approve_body(client, pid), headers=ADMIN)
    assert r.status_code == 409


# ---- figures ----
def test_only_figure_pages_stay_visible_after_approval(client):
    pid = make_scanned(client, key="BADC", pages=3)
    run_extraction(client, pid)
    assign_kid(client, pid)
    body = approve_body(client, pid)
    body["questions"][1]["figure_page"] = 2          # question 2 shows page 2
    client.post(f"/api/admin/papers/{pid}/extraction/approve", json=body, headers=ADMIN)
    aid = client.post(f"/api/papers/{pid}/start", headers=KID).json()["attempt_id"]
    qs = client.get(f"/api/attempts/{aid}", headers=KID).json()["questions"]
    assert [q["figure_page"] for q in qs] == [None, 2, None, None]
    assert client.get(f"/api/papers/{pid}/pages/2", headers=KID).status_code == 200
    assert client.get(f"/api/papers/{pid}/pages/3", headers=KID).status_code == 404   # may hold the answers
    assert client.get(f"/api/papers/{pid}/pages/1", headers=KID).status_code == 404
    assert client.get(f"/api/papers/{pid}/pages/2", headers=SIB).status_code == 404   # not assigned
    assert client.get(f"/api/papers/{pid}/pages/3", headers=ADMIN).status_code == 200


def test_old_database_gets_all_new_columns(client):
    from sqlalchemy import text, inspect
    from app import main
    from app.db import engine
    with engine.begin() as c:
        c.execute(text("ALTER TABLE questions RENAME TO questions_old"))
        c.execute(text("CREATE TABLE questions (id INTEGER PRIMARY KEY, stem TEXT, options JSON, correct_index INTEGER, "
                       "explanation TEXT, topic VARCHAR(80), difficulty INTEGER)"))
    main.init_db(); main.init_db()
    assert "figure_page" in {c["name"] for c in inspect(engine).get_columns("questions")}


def test_result_includes_figure_page_and_paper_info_for_the_results_screen(client):
    pid = make_scanned(client, key="BADC", pages=3)
    run_extraction(client, pid)
    assign_kid(client, pid)
    body = approve_body(client, pid)
    body["questions"][0]["figure_page"] = 2
    client.post(f"/api/admin/papers/{pid}/extraction/approve", json=body, headers=ADMIN)
    aid = client.post(f"/api/papers/{pid}/start", headers=KID).json()["attempt_id"]
    client.post(f"/api/attempts/{aid}/submit", headers=KID)
    res = client.get(f"/api/attempts/{aid}/result", headers=KID).json()
    assert res["paper_id"] == pid and res["page_count"] == 3
    assert [q["figure_page"] for q in res["questions"]] == [2, None, None, None]
    # the figure page is still viewable by the learner after finishing, other pages are not
    assert client.get(f"/api/papers/{pid}/pages/2", headers=KID).status_code == 200
    assert client.get(f"/api/papers/{pid}/pages/3", headers=KID).status_code == 404


# ---- editing an approved paper ----
def approved_paper(client, key="BADC"):
    pid = make_scanned(client, key=key, pages=3)
    run_extraction(client, pid)
    assign_kid(client, pid)
    assert client.post(f"/api/admin/papers/{pid}/extraction/approve", json=approve_body(client, pid), headers=ADMIN).status_code == 200
    return pid


def test_edit_screen_loads_the_questions_with_their_answers(client):
    pid = approved_paper(client)
    r = client.get(f"/api/admin/papers/{pid}/questions", headers=ADMIN).json()
    assert [q["answer"] for q in r["items"]] == list("BADC") and r["page_count"] == 3
    assert client.get(f"/api/admin/papers/{pid}/questions", headers=KID).status_code == 403


def test_edit_needs_text_questions(client):
    pid = make_scanned(client)
    assert client.get(f"/api/admin/papers/{pid}/questions", headers=ADMIN).status_code == 409
    assert client.put(f"/api/admin/papers/{pid}/questions", json={"questions": []}, headers=ADMIN).status_code in (409, 422)


def test_edit_changes_text_and_answer_and_fixes_finished_scores(client):
    pid = approved_paper(client)
    url = f"/api/admin/papers/{pid}/questions"
    aid = client.post(f"/api/papers/{pid}/start", headers=KID).json()["attempt_id"]
    qs = client.get(f"/api/attempts/{aid}", headers=KID).json()["questions"]
    for q, pick in zip(qs, [1, 0, 3, 2]):          # all four match the key BADC
        client.put(f"/api/attempts/{aid}/answers/{q['id']}", json={"selected": pick}, headers=KID)
    assert client.post(f"/api/attempts/{aid}/submit", headers=KID).json()["score"] == 4
    body = {"questions": client.get(url, headers=ADMIN).json()["items"]}
    body["questions"][0]["answer"] = "C"            # the key was wrong on Q1
    body["questions"][1]["stem"] = "Fixed wording"
    body["questions"][2]["figure_page"] = 2
    r = client.put(url, json=body, headers=ADMIN)
    assert r.status_code == 200 and r.json() == {"ok": True, "answers_changed": 1, "scores_updated": 1}
    res = client.get(f"/api/attempts/{aid}/result", headers=KID).json()
    assert res["score"] == 3 and res["questions"][0]["correct_index"] == 2
    assert res["questions"][1]["stem"] == "Fixed wording" and res["questions"][2]["figure_page"] == 2


def test_edit_validation_and_in_progress_block(client):
    pid = approved_paper(client)
    url = f"/api/admin/papers/{pid}/questions"
    good = client.get(url, headers=ADMIN).json()["items"]
    assert client.put(url, json={"questions": good[:3]}, headers=ADMIN).status_code == 422
    for change in [{"stem": ""}, {"explanation": ""}, {"options": ["a", "a", "b", "c"]},
                   {"options": ["a", "b", "c"], "answer": "A"}, {"figure_page": 9}]:
        bad = [dict(q) for q in good]; bad[1].update(change)
        assert client.put(url, json={"questions": bad}, headers=ADMIN).status_code == 422, change
    assert client.get(url, headers=ADMIN).json()["items"] == good          # nothing changed
    client.post(f"/api/papers/{pid}/start", headers=KID)
    assert client.put(url, json={"questions": good}, headers=ADMIN).status_code == 409


# ---- no answer key: the AI finds the answers ----
def test_upload_without_a_key_uses_the_ai_answers(client):
    r = client.post("/api/admin/papers/upload", headers=ADMIN, data={
        "title": "No key", "section": "maths", "minutes": "10", "question_count": "4"},
        files=[("files", ("a.png", io.BytesIO(png()), "image/png"))])
    assert r.status_code == 201, r.text
    pid = r.json()["id"]
    assign_kid(client, pid)
    assert client.get("/api/papers", headers=KID).json() == []                       # not ready to sit
    assert client.post(f"/api/papers/{pid}/start", headers=KID).status_code == 404
    run_extraction(client, pid, ai_result(n=4))
    ex = client.get(f"/api/admin/papers/{pid}/extraction", headers=ADMIN).json()
    assert ex["has_key"] is False and all(i["admin_answer"] is None for i in ex["items"])
    assert [i["ai_answer"] for i in ex["items"]] == [1, 1, 1, 1]                      # the AI said B each time
    body = {"questions": [{"position": i["position"], "stem": i["stem"], "options": i["options"],
                           "answer": "ABCD"[i["ai_answer"]], "explanation": i["explanation"],
                           "topic": i["topic"], "difficulty": i["difficulty"], "figure_page": None}
                          for i in ex["items"]]}
    assert client.post(f"/api/admin/papers/{pid}/extraction/approve", json=body, headers=ADMIN).status_code == 200
    assert len(client.get("/api/papers", headers=KID).json()) == 1                   # now it can be sat
    got = client.get(f"/api/admin/papers/{pid}/questions", headers=ADMIN).json()["items"]
    assert [q["answer"] for q in got] == [q["answer"] for q in body["questions"]]
