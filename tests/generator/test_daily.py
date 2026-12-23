import json
import random
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "generator"))
import daily  # noqa: E402

N = 4
SLOTS = [{"topic": t, "difficulty": d} for t, d in [("number", 2), ("geometry", 3), ("fractions", 4), ("probability", 5)]]
JOB = {"learner_id": 7, "exam": "selective", "exam_name": "NSW Selective", "section": "maths",
       "section_name": "Mathematical Reasoning", "style": "tricky word problems", "questions": N, "minutes": 10,
       "options": 5, "for_date": "2026-01-05", "title": "Maths 2026-01-05", "slots": SLOTS}


def good(slot, answer="C", **over):
    q = {"slot": slot, "stem": f"Question number {slot}: a made-up situation with its own words {slot * 7}?",
         "options": [f"{slot}0", f"{slot}1", f"{slot}2", f"{slot}3", f"{slot}4"], "answer": answer,
         "explanation": "First do this, then do that. So the answer is C."}
    return {**q, **over}


class FakeApi:
    def __init__(self, plan=None, reject=()):
        self.reject, self.published, self.failures, self._plan = set(reject), [], [], plan or []
        self.similarity_calls, self.claimed, self.taken, self.failed_requests = [], [], set(), []

    def plan(self): return self._plan

    def similarity(self, learner_id, stems):
        self.similarity_calls.append(list(stems))
        return [{"ok": not any(r in s for r in self.reject), "reason": "too similar to an earlier question", "score": 0.4}
                for s in stems]

    def publish(self, body):
        self.published.append(body)
        return {"id": len(self.published)}

    def claim_request(self, request_id):
        if request_id in self.taken:
            raise RuntimeError("409 This request is not waiting")
        self.claimed.append(request_id)

    def report_failure(self, learner_id, exam, section, reason, details, request_id=None):
        self.failures.append((learner_id, reason, details))
        self.failed_requests.append(request_id)


class Runner:
    """Scripted claude: `writer(slots)` returns questions; `solver(question)` returns the blind answer."""
    def __init__(self, writer=None, solver=None):
        self.writer = writer or (lambda nums, rnd: [good(n) for n in nums])
        self.solver = solver or (lambda q: "C")   # every good() question has answer C
        self.prompts, self.rounds = [], 0

    def __call__(self, prompt, work, timeout, tools="Read"):
        self.prompts.append(prompt)
        if prompt.startswith("Solve each"):
            items = json.loads(prompt.split("\n\n", 1)[1])
            return json.dumps({"answers": [{"number": i["number"], "answer": self.solver(i)} for i in items]})
        nums = [int(l.split(".")[0]) for l in prompt.splitlines() if l[:1].isdigit() and ". topic:" in l]
        self.rounds += 1
        return json.dumps({"questions": self.writer(nums, self.rounds)})


def run(api=None, runner=None):
    api, runner = api or FakeApi(), runner or Runner()
    return daily.make_paper(api, JOB, runner, log=lambda *_: None, rng=random.Random(1)), api, runner


def test_a_clean_run_builds_a_five_option_paper():
    (body, notes), api, runner = run()
    assert body and len(body["questions"]) == N and runner.rounds == 1
    for i, q in enumerate(body["questions"]):
        assert len(q["options"]) == 5 and q["answer"] in "ABCDE"
        assert q["topic"] == SLOTS[i]["topic"] and q["difficulty"] == SLOTS[i]["difficulty"]
        assert q["options"][ord(q["answer"]) - 65] == f"{i + 1}2"                     # the right option survived the shuffle
    assert body["checks"]["blind_matches"] == N and body["checks"]["rounds"] == 1
    assert [q["difficulty"] for q in body["questions"]] == [2, 3, 4, 5]               # easy to hard


def test_the_model_never_sees_who_the_paper_is_for():
    (_, _), _, runner = run()
    text = " ".join(runner.prompts)
    assert "learner" not in text.lower() and "7" not in runner.prompts[0].split("Slots")[0]
    assert "A, B, C, D, E" in runner.prompts[0] and "Mathematical Reasoning" in runner.prompts[0]


def test_a_second_solve_disagreement_is_regenerated_then_accepted():
    state = {"first": True}
    def solver(q):
        if q["number"] == 2 and state["first"]:
            state["first"] = False
            return "A"                          # disagrees once
        return {1: "C", 2: "C", 3: "C", 4: "C"}[q["number"]]
    def writer(nums, rnd):
        return [good(n, stem=f"Round {rnd} version of question {n}, quite different wording each time {n * 11}") for n in nums]
    (body, notes), api, runner = run(runner=Runner(writer=writer, solver=solver))
    assert body and runner.rounds == 2 and body["checks"]["rounds"] == 2 and body["checks"]["rejected"] == 1
    assert any("second solve chose A" in n for n in notes)
    assert "Round 2 version of question 2" in body["questions"][1]["stem"]
    assert "Round 2" not in body["questions"][0]["stem"]                                # others kept from round 1


def test_questions_too_like_earlier_ones_are_replaced():
    def writer(nums, rnd):
        return [good(n, stem=("REPEAT " if (n == 3 and rnd == 1) else "") + f"Fresh wording for item {n}, round {rnd} {n * 13}") for n in nums]
    (body, notes), api, _ = run(api=FakeApi(reject=["REPEAT"]), runner=Runner(writer=writer))
    assert body and any("too similar" in n for n in notes) and "REPEAT" not in body["questions"][2]["stem"]
    assert len(api.similarity_calls) == 2 and len(api.similarity_calls[1]) == N - 1 + 1   # kept ones first, then the new one


def test_after_three_rounds_a_paper_with_a_gap_is_not_made():
    def writer(nums, rnd):
        return [good(n, answer="C") for n in nums]
    def solver(q):                                # question 4 can never be confirmed
        return "A" if q["number"] == 4 else "C"
    (body, notes), api, runner = run(runner=Runner(writer=writer, solver=solver))
    assert body is None and runner.rounds == daily.MAX_ROUNDS
    assert notes[-1] == "Only 3 of 4 questions passed every check"


def test_bad_questions_are_dropped_with_a_reason():
    bad = [good(1, options=["a", "b", "c", "d"]),                       # four options
           good(2, stem="Look at the diagram below and say how many sides the shape has"),
           good(3, options=["x", "y", "z", "w", "all of the above"]),
           good(4, answer="Z")]
    (body, notes), _, runner = run(runner=Runner(writer=lambda nums, rnd: bad if rnd == 1 else [good(n) for n in nums]))
    joined = " | ".join(notes)
    assert "needs 5 options, got 4" in joined and "picture that cannot be shown" in joined
    assert "all/none of the above" in joined and "no valid correct answer letter" in joined
    assert body and runner.rounds == 2


def test_missing_questions_and_garbage_replies_are_survived():
    def writer(nums, rnd):
        return [good(n) for n in nums if n != 2] if rnd == 1 else [good(n) for n in nums]
    (body, notes), _, _ = run(runner=Runner(writer=writer))
    assert body and any("did not return this question" in n for n in notes)
    class Garbage(Runner):
        def __call__(self, prompt, work, timeout, tools="Read"):
            raise RuntimeError("claude exited with code 1")
    (body, notes), _, _ = run(runner=Garbage())
    assert body is None and any("question-writing call failed" in n for n in notes)


def test_leading_letters_are_stripped_and_numeric_options_go_in_order():
    q = daily.clean_question(good(1, options=["A) 12", "B) 7", "C) 30", "D) 9", "E) 21"], answer="C"), 5)
    assert q["options"] == ["12", "7", "30", "9", "21"]
    options, answer = daily.arrange_options(q["options"], "C", random.Random(3))
    assert options == ["7", "9", "12", "21", "30"] and answer == "E"                     # 30 is still the correct one
    words, ans = daily.arrange_options(["red", "blue", "green", "pink", "gold"], "B", random.Random(3))
    assert sorted(words) == sorted(["red", "blue", "green", "pink", "gold"]) and words[ord(ans) - 65] == "blue"


def test_process_plan_publishes_and_reports_failures():
    api = FakeApi(plan=[JOB, {**JOB, "learner_id": 8}])
    calls = {"n": 0}
    def solver(q):
        calls["n"] += 1
        return "C" if calls["n"] <= N else "A"                      # the second learner's paper can never be confirmed
    made, failed = daily.process_plan(api, runner=Runner(solver=solver), log=lambda *_: None, rng=random.Random(2))
    assert (made, failed) == (1, 1) and len(api.published) == 1 and api.published[0]["learner_id"] == 7
    assert api.failures[0][0] == 8 and "Only 0 of 4" in api.failures[0][1]
    assert any("second solve chose A" in d for d in api.failures[0][2])


def test_a_server_that_refuses_the_paper_is_reported_not_crashed():
    class Refusing(FakeApi):
        def publish(self, body): raise RuntimeError("POST /api/generator/papers -> 422 Question 2: too similar")
    api = Refusing(plan=[JOB])
    assert daily.process_plan(api, runner=Runner(), log=lambda *_: None) == (0, 1)
    assert "422" in api.failures[0][1]


# ---- the Generate button: requests ----
REQ = {**JOB, "request_id": 41, "title": "Maths practice 2026-01-05"}


def test_a_request_is_claimed_and_its_id_goes_back_with_the_paper():
    api = FakeApi(plan=[REQ])
    assert daily.process_plan(api, runner=Runner(), log=lambda *_: None) == (1, 0)
    assert api.claimed == [41] and api.published[0]["request_id"] == 41


def test_a_request_someone_else_took_is_skipped_without_a_fuss():
    api = FakeApi(plan=[REQ]); api.taken.add(41)
    assert daily.process_plan(api, runner=Runner(), log=lambda *_: None) == (0, 0)
    assert api.published == [] and api.failures == []


def test_a_failed_request_reports_its_id_so_the_screen_can_show_why():
    api = FakeApi(plan=[REQ])
    assert daily.process_plan(api, runner=Runner(solver=lambda q: "A"), log=lambda *_: None) == (0, 1)
    assert api.failed_requests == [41]


def test_run_until_idle_picks_up_new_work_but_never_retries_a_failure():
    class Growing(FakeApi):
        def __init__(self):
            super().__init__(plan=[REQ])
            self.calls = 0
        def plan(self):
            self.calls += 1
            return [REQ] + ([{**REQ, "request_id": 42}] if self.calls >= 2 else [])    # a second request appears mid-run
    api = Growing()
    calls = {"n": 0}
    def solver(q):
        calls["n"] += 1
        return "C" if calls["n"] > 60 else "A"                          # request 41 fails every round; 42 never gets "C" early either
    made, failed = daily.run_until_idle(api, runner=Runner(solver=solver), log=lambda *_: None)
    assert api.claimed == [41, 42] and failed == 2 and made == 0         # each tried once, not endlessly
