from datetime import date, timedelta

import pytest
from conftest import auth

from app import daily, examconfig, similarity
from app.config import settings
from app.db import SessionLocal
from app.models import Paper

ADMIN, KID, SIB = auth("mum"), auth("kid"), auth("sib")
GEN = {"X-Generator-Key": "gen-key-for-tests"}
KID_ID, SIB_ID = 3, 4
TODAY = date.today().isoformat()

STEMS = [
    "A baker packs 36 muffins into boxes of 4 and then sells 3 boxes. How many muffins are left?",
    "The perimeter of a square garden is 48 metres. What is the area of the garden in square metres?",
    "Which number comes next in the pattern 2, 6, 18, 54, and so on, if each term is multiplied by the same number?",
    "A train leaves at 9:45 am and the trip takes 2 hours 50 minutes. At what time does it arrive?",
    "Three friends share a prize in the ratio 2 to 3 to 5. The smallest share is 14 dollars. How much is the prize?",
]


@pytest.fixture(autouse=True)
def gen_key(monkeypatch):
    monkeypatch.setattr(settings, "generator_api_key", "gen-key-for-tests")


def turn_on(client, learner=KID_ID, section="maths", questions=5, minutes=10, enabled=True):
    r = client.put("/api/admin/daily", json={"learner_id": learner, "exam": "selective", "section": section,
                                              "enabled": enabled, "questions": questions, "minutes": minutes}, headers=ADMIN)
    assert r.status_code == 200, r.text


def question(i, stems=STEMS, options=5, **over):
    q = {"stem": stems[i], "options": [f"{i}{c}" for c in "ABCDEFG"[:options]], "answer": "C",
         "explanation": "Work it out step by step.", "topic": "number", "difficulty": 3}
    return {**q, **over}


def paper_body(n=5, learner=KID_ID, **over):
    body = {"learner_id": learner, "exam": "selective", "section": "maths", "for_date": TODAY,
            "title": "Maths today", "questions": [question(i) for i in range(n)], "checks": {"blind_matches": n}}
    return {**body, **over}


# ---- config ----
def test_config_files_are_read_and_selective_has_five_options():
    exams = examconfig.load_exams()
    assert set(exams) >= {"selective", "oc"}
    sections = {s["id"]: s for s in exams["selective"]["sections"]}
    assert set(sections) == {"maths", "thinking"}            # reading and writing are later releases
    assert sections["maths"]["options"] == 5 and sections["maths"]["daily_questions"] == 15
    assert examconfig.options_for("selective", "maths") == 5


def test_broken_config_file_is_skipped(tmp_path, monkeypatch):
    (tmp_path / "bad.yaml").write_text("exam: [unclosed", encoding="utf-8")
    (tmp_path / "ok.yaml").write_text("exam: x\nsections:\n  - id: s\n    options: 4\n    topics: [a]\n", encoding="utf-8")
    monkeypatch.setattr(settings, "exams_dir", str(tmp_path))
    assert set(examconfig.load_exams()) == {"x"}


# ---- slots ----
def test_slots_spread_topics_and_climb_in_difficulty():
    section = examconfig.get_section("selective", "maths")
    s = daily.slots(section, 15, "seed")
    assert len(s) == 15 and [x["difficulty"] for x in s] == sorted(x["difficulty"] for x in s)
    assert s[0]["difficulty"] == 2 and s[-1]["difficulty"] == 5
    assert len({x["topic"] for x in s}) >= 7
    assert daily.slots(section, 15, "seed") == s            # same seed, same plan
    assert daily.default_minutes(section, 15) == 17


# ---- similarity ----
def test_similarity_rules():
    a = "Mia has 12 apples and gives 5 to Sam. How many apples does Mia have left?"
    assert similarity.compare(a, a)[0]
    swapped = "Leo has 30 pears and gives 8 to Zoe. How many pears does Leo have left?"
    assert similarity.compare(a, swapped)[0]                  # same shape, different numbers and names
    assert similarity.compare(a, STEMS[1])[0] is None
    res = similarity.check_against([STEMS[0], STEMS[1], STEMS[0]], [])
    assert [r["ok"] for r in res] == [True, True, False]    # the repeat inside the same batch is caught


# ---- settings and the plan ----
def test_settings_need_an_admin_and_valid_values(client):
    body = {"learner_id": KID_ID, "exam": "selective", "section": "maths", "enabled": True, "questions": 5, "minutes": 10}
    assert client.put("/api/admin/daily", json=body, headers=KID).status_code == 403
    assert client.put("/api/admin/daily", json={**body, "section": "nope"}, headers=ADMIN).status_code == 422
    assert client.put("/api/admin/daily", json={**body, "learner_id": 1}, headers=ADMIN).status_code == 422  # an admin
    assert client.put("/api/admin/daily", json={**body, "questions": 0}, headers=ADMIN).status_code == 422
    turn_on(client)
    turn_on(client, questions=6)                              # updating, not duplicating
    got = client.get("/api/admin/daily", headers=ADMIN).json()
    assert [s["questions"] for s in got["settings"]] == [6]
    assert {l["id"] for l in got["learners"]} == {KID_ID, SIB_ID}
    assert [e["id"] for e in got["exams"]] == ["selective", "oc"]       # Selective is the default choice
    assert got["exams"][0]["sections"][0]["options"] == 5


def test_plan_lists_only_enabled_active_learners_and_papers_not_made_yet(client):
    assert client.get("/api/generator/plan", headers=GEN).json() == []
    turn_on(client); turn_on(client, learner=SIB_ID, enabled=False)
    plan = client.get("/api/generator/plan", headers=GEN).json()
    assert len(plan) == 1
    p = plan[0]
    assert p["learner_id"] == KID_ID and p["questions"] == 5 and p["minutes"] == 10 and p["options"] == 5
    assert len(p["slots"]) == 5 and p["for_date"] == TODAY and "Mathematical Reasoning" in p["title"]
    client.patch(f"/api/admin/profiles/{KID_ID}", json={"active": False}, headers=ADMIN)
    assert client.get("/api/generator/plan", headers=GEN).json() == []


def test_generator_endpoints_need_the_key(client):
    for path in ["/api/generator/plan"]:
        assert client.get(path).status_code == 401
        assert client.get(path, headers=auth("mum")).status_code == 401


# ---- publishing ----
def test_publish_makes_the_paper_assigns_it_and_tells_the_admin(client):
    turn_on(client)
    r = client.post("/api/generator/papers", json=paper_body(), headers=GEN)
    assert r.status_code == 201, r.text
    assert client.get("/api/generator/plan", headers=GEN).json() == []        # nothing left to make
    mine = client.get("/api/papers", headers=KID).json()
    assert len(mine) == 1 and mine[0]["question_count"] == 5 and mine[0]["minutes"] == 10
    assert client.get("/api/papers", headers=SIB).json() == []
    row = [p for p in client.get("/api/admin/papers", headers=ADMIN).json() if p["id"] == r.json()["id"]][0]
    assert row["origin"] == "generated" and row["checks"] == {"blind_matches": 5} and row["status"] == "published"
    inbox = client.get("/api/admin/inbox", headers=ADMIN).json()
    assert inbox["unread"] == 1 and inbox["items"][0]["kind"] == "published" and inbox["items"][0]["paper_id"] == r.json()["id"]
    # the child can sit it: five options each, answers hidden until submit
    aid = client.post(f"/api/papers/{mine[0]['id']}/start", headers=KID).json()["attempt_id"]
    qs = client.get(f"/api/attempts/{aid}", headers=KID).json()["questions"]
    assert all(len(q["options"]) == 5 for q in qs) and "explanation" not in str(qs)


def test_publish_rejects_bad_papers_and_changes_nothing(client):
    turn_on(client)
    def rejected(body, code=422):
        r = client.post("/api/generator/papers", json=body, headers=GEN)
        assert r.status_code == code, (r.status_code, r.text)
    rejected(paper_body(n=4))                                                    # too few questions
    four = paper_body(); four["questions"][2] = question(2, options=4); rejected(four)   # wrong option count
    dup = paper_body(); dup["questions"][3] = question(0); rejected(dup)         # a repeat inside the paper
    rejected(paper_body(learner=SIB_ID))                                         # not switched on for that learner
    rejected(paper_body(for_date=(date.today() + timedelta(days=5)).isoformat()))
    rejected(paper_body(for_date="yesterday"))
    rejected(paper_body(section="thinking"))
    bad = paper_body(); bad["questions"][0]["answer"] = "G"; rejected(bad)
    short = paper_body(); short["questions"][0]["explanation"] = ""; rejected(short)
    with SessionLocal() as db:
        assert db.query(Paper).count() == 0
    assert client.get("/api/admin/inbox", headers=ADMIN).json()["unread"] == 0


def test_only_one_paper_per_learner_section_and_day(client):
    turn_on(client)
    assert client.post("/api/generator/papers", json=paper_body(), headers=GEN).status_code == 201
    again = paper_body(); again["questions"] = [question(i, stems=[s + " Explain." for s in STEMS]) for i in range(5)]
    assert client.post("/api/generator/papers", json=again, headers=GEN).status_code == 409


def test_a_pulled_paper_is_not_made_again_today(client):
    turn_on(client)
    pid = client.post("/api/generator/papers", json=paper_body(), headers=GEN).json()["id"]
    client.patch(f"/api/admin/papers/{pid}", json={"status": "pulled"}, headers=ADMIN)
    assert client.get("/api/generator/plan", headers=GEN).json() == []
    assert client.get("/api/papers", headers=KID).json() == []


def test_new_questions_must_differ_from_the_last_30_days(client):
    turn_on(client)
    client.post("/api/generator/papers", json=paper_body(), headers=GEN)
    r = client.post("/api/generator/similarity", json={"learner_id": KID_ID, "stems": [
        STEMS[0], "Which month comes right after the month that has the fewest days in the year?"]}, headers=GEN)
    assert [x["ok"] for x in r.json()["results"]] == [False, True]
    # another learner has no such history
    assert client.post("/api/generator/similarity", json={"learner_id": SIB_ID, "stems": [STEMS[0]]},
                       headers=GEN).json()["results"][0]["ok"] is True


# ---- failures and the inbox ----
def test_failures_reach_the_inbox_and_can_be_marked_read(client):
    r = client.post("/api/generator/failures", json={"learner_id": KID_ID, "exam": "selective", "section": "maths",
                    "reason": "Only 12 of 15 questions passed the checks", "details": ["Q3: second solve disagreed"]},
                    headers=GEN)
    assert r.status_code == 201
    inbox = client.get("/api/admin/inbox", headers=ADMIN).json()
    assert inbox["unread"] == 1 and inbox["items"][0]["kind"] == "failed"
    assert "Q3: second solve disagreed" in inbox["items"][0]["body"]
    assert client.get("/api/admin/inbox", headers=KID).status_code == 403
    client.post("/api/admin/inbox/read", json={"ids": []}, headers=ADMIN)
    assert client.get("/api/admin/inbox", headers=ADMIN).json()["unread"] == 1
    client.post("/api/admin/inbox/read", json={}, headers=ADMIN)
    assert client.get("/api/admin/inbox", headers=ADMIN).json()["unread"] == 0


# ---- expiry ----
def test_an_old_unstarted_daily_paper_disappears(client):
    turn_on(client)
    old = (date.today() - timedelta(days=1)).isoformat()
    pid = client.post("/api/generator/papers", json=paper_body(for_date=old), headers=GEN).json()["id"]
    assert len(client.get("/api/papers", headers=KID).json()) == 1
    with SessionLocal() as db:
        db.get(Paper, pid).for_date = (date.today() - timedelta(days=3)).isoformat()
        db.commit()
    assert client.get("/api/papers", headers=KID).json() == []


# ---- the Generate button ----
from app import autorun  # noqa: E402
from app.models import GenerationRequest  # noqa: E402


def press(client, learners=(KID_ID,), questions=5, minutes=10, headers=ADMIN, **over):
    body = {"learner_ids": list(learners), "exam": "selective", "section": "maths", "questions": questions, "minutes": minutes, **over}
    return client.post("/api/admin/generate", json=body, headers=headers)


def test_generate_queues_one_request_per_learner_and_lists_them(client):
    r = press(client, learners=[KID_ID, SIB_ID, KID_ID])                    # a repeated learner counts once
    assert r.status_code == 201, r.text
    got = r.json()
    assert [x["learner_id"] for x in got["requests"]] == [KID_ID, SIB_ID] and {x["status"] for x in got["requests"]} == {"queued"}
    assert got["generator"].startswith("off:")                              # tests never start the real script
    listed = client.get("/api/admin/generate", headers=ADMIN).json()
    assert [x["learner"] for x in listed["requests"]] == ["Sib", "Kid"] and listed["generator_running"] is False


def test_generate_validation_and_admin_only(client):
    assert press(client, headers=KID).status_code == 403
    assert press(client, learners=[1]).status_code == 422                   # an admin is not a learner
    assert press(client, learners=[99]).status_code == 422
    assert press(client, section="nope").status_code == 422
    assert press(client, questions=0).status_code == 422
    assert press(client, learners=[]).status_code == 422
    client.patch(f"/api/admin/profiles/{SIB_ID}", json={"active": False}, headers=ADMIN)
    assert press(client, learners=[SIB_ID]).status_code == 422


def test_too_many_waiting_requests_are_refused(client):
    for _ in range(12):
        assert press(client).status_code == 201
    assert press(client).status_code == 409


def test_a_request_goes_through_plan_claim_publish_and_needs_no_daily_setting(client):
    rid = press(client).json()["requests"][0]["id"]
    plan = client.get("/api/generator/plan", headers=GEN).json()
    assert len(plan) == 1 and plan[0]["request_id"] == rid and plan[0]["questions"] == 5 and len(plan[0]["slots"]) == 5
    body = paper_body(request_id=rid)
    assert client.post("/api/generator/papers", json=body, headers=GEN).status_code == 409        # not claimed yet
    assert client.post(f"/api/generator/requests/{rid}/claim", headers=GEN).status_code == 200
    assert client.post(f"/api/generator/requests/{rid}/claim", headers=GEN).status_code == 409    # only once
    assert client.get("/api/generator/plan", headers=GEN).json() == []                            # running, not queued
    r = client.post("/api/generator/papers", json=body, headers=GEN)
    assert r.status_code == 201, r.text
    listed = client.get("/api/admin/generate", headers=ADMIN).json()["requests"][0]
    assert listed["status"] == "done" and listed["paper_id"] == r.json()["id"]
    paper = [p for p in client.get("/api/admin/papers", headers=ADMIN).json() if p["id"] == r.json()["id"]][0]
    assert paper["origin"] == "requested" and paper["minutes"] == 10
    assert len(client.get("/api/papers", headers=KID).json()) == 1                                # assigned to the learner


def test_requested_papers_do_not_use_up_the_daily_paper_and_do_not_expire(client):
    turn_on(client)
    rid = press(client).json()["requests"][0]["id"]
    client.post(f"/api/generator/requests/{rid}/claim", headers=GEN)
    pid = client.post("/api/generator/papers", json=paper_body(request_id=rid), headers=GEN).json()["id"]
    plan = client.get("/api/generator/plan", headers=GEN).json()
    assert len(plan) == 1 and "request_id" not in plan[0]                   # the daily paper is still due
    with SessionLocal() as db:
        db.get(Paper, pid).created_at = db.get(Paper, pid).created_at - timedelta(days=9)
        db.commit()
    assert len(client.get("/api/papers", headers=KID).json()) == 1


def test_a_paper_must_match_its_request(client):
    rid = press(client).json()["requests"][0]["id"]
    client.post(f"/api/generator/requests/{rid}/claim", headers=GEN)
    assert client.post("/api/generator/papers", json=paper_body(request_id=rid, learner=SIB_ID), headers=GEN).status_code == 409
    assert client.post("/api/generator/papers", json=paper_body(n=4, request_id=rid), headers=GEN).status_code == 422
    assert client.post("/api/generator/papers", json=paper_body(request_id=999), headers=GEN).status_code == 409
    assert client.get("/api/admin/generate", headers=ADMIN).json()["requests"][0]["status"] == "running"


def test_a_failure_marks_the_request_failed_with_the_reason(client):
    rid = press(client).json()["requests"][0]["id"]
    client.post(f"/api/generator/requests/{rid}/claim", headers=GEN)
    client.post("/api/generator/failures", json={"learner_id": KID_ID, "exam": "selective", "section": "maths",
                "request_id": rid, "reason": "Only 3 of 5 questions passed every check", "details": []}, headers=GEN)
    got = client.get("/api/admin/generate", headers=ADMIN).json()["requests"][0]
    assert got["status"] == "failed" and "Only 3 of 5" in got["error"]
    assert client.get("/api/admin/inbox", headers=ADMIN).json()["unread"] == 1


def test_a_request_stuck_running_is_marked_failed_after_a_while(client):
    rid = press(client).json()["requests"][0]["id"]
    client.post(f"/api/generator/requests/{rid}/claim", headers=GEN)
    with SessionLocal() as db:
        db.get(GenerationRequest, rid).started_at -= timedelta(hours=5)
        db.commit()
    got = client.get("/api/admin/generate", headers=ADMIN).json()["requests"][0]
    assert got["status"] == "failed" and "stopped" in got["error"]


# ---- starting the script ----
def test_autorun_starts_the_script_once_and_never_with_user_text(monkeypatch):
    monkeypatch.setattr(autorun, "_proc", None)
    monkeypatch.setattr(settings, "generator_autorun", True)
    calls = []
    class Proc:
        def poll(self): return None
    def fake_popen(cmd, **kw):
        calls.append((cmd, kw)); return Proc()
    monkeypatch.setattr(autorun.subprocess, "Popen", fake_popen)
    assert autorun.start() == "started" and autorun.start() == "already-running" and len(calls) == 1
    cmd, kw = calls[0]
    assert cmd[1].endswith("daily.py") and len(cmd) == 2                          # a fixed command, no arguments
    assert kw["env"]["GENERATOR_API_KEY"] == "gen-key-for-tests" and kw["env"]["API_URL"] == settings.self_url


def test_autorun_explains_why_it_is_off(monkeypatch):
    monkeypatch.setattr(autorun, "_proc", None)
    monkeypatch.setattr(settings, "generator_autorun", False)
    assert autorun.start().startswith("off:")
    monkeypatch.setattr(settings, "generator_autorun", True); monkeypatch.setattr(settings, "generator_api_key", "")
    assert "GENERATOR_API_KEY" in autorun.start()
    monkeypatch.setattr(settings, "generator_api_key", "k")
    monkeypatch.setattr(autorun.subprocess, "Popen", lambda *a, **k: (_ for _ in ()).throw(OSError("nope")))
    assert autorun.start().startswith("off:could not start")                       # never raises
