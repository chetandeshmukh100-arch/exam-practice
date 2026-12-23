"""Make each learner's daily paper with `claude -p`. Runs on the home computer.

  python generator/daily.py            make every paper that is due today, then stop
  python generator/daily.py --watch    keep checking every 10 minutes (Ctrl+C to stop)
  python generator/daily.py --plan     only show what would be made

For every paper: write the questions, check the format, solve them again blind, reject repeats of
earlier questions, retry the weak ones (up to 2 more rounds), shuffle the options and publish.
If any question is still missing after the last round, nothing is published and the admin inbox
says why. Settings come from generator/.env (see generator/.env.example). Standard library only.
"""
import argparse
import json
import os
import random
import re
import shutil
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract import LETTERS, Api, load_env, parse_json, run_claude  # noqa: E402

PROMPTS = Path(__file__).resolve().parent / "prompts"
MAX_ROUNDS = 3  # the first try plus two regenerations of the questions that failed

# Words that mean the question needs a picture we cannot show.
_VISUAL = re.compile(r"\b(diagram|picture|image|figure|shown (?:below|above)|the graph|the chart|net of)\b", re.I)
_LEAD_LETTER = re.compile(r"^\(?[A-Ha-h][\).:]\s+")
_VAGUE = re.compile(r"(all|none) of the above|both [a-e] and [a-e]", re.I)


# ---------- prompts ----------
def render(name: str, **values) -> str:
    text = (PROMPTS / name).read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace(f"<<{key}>>", str(value))
    return text


def generation_prompt(job: dict, slots: list[tuple[int, dict]], rejected: list[str]) -> str:
    n = job["options"]
    lines = "\n".join(f"{num}. topic: {s['topic']}, difficulty: {s['difficulty']}" for num, s in slots)
    extra = ""
    if rejected:
        extra = ("- These earlier attempts were rejected, so write different questions on new themes:\n"
                 + "\n".join(f"  * {r[:160]}" for r in rejected[-8:]) + "\n")
    return render("generate.md", exam_name=job["exam_name"], section_name=job["section_name"], style=job["style"],
                  count=len(slots), options=n, letters=", ".join(LETTERS[:n]), slots=lines, extra=extra)


def blind_prompt(questions: list[tuple[int, dict]]) -> str:
    items = [{"number": num, "question": q["stem"], "options": {LETTERS[i]: o for i, o in enumerate(q["options"])}}
             for num, q in questions]
    return render("blind.md", questions=json.dumps(items, ensure_ascii=False))


# ---------- checking what the model returned ----------
def clean_question(raw: dict, n_options: int) -> dict | str:
    """A tidy question dict, or a string saying why it cannot be used."""
    stem = str(raw.get("stem", "")).strip()
    options = [_LEAD_LETTER.sub("", str(o).strip()) for o in raw.get("options", [])]
    answer = str(raw.get("answer", "")).strip().upper()[:1]
    explanation = str(raw.get("explanation", "")).strip()
    if not 15 <= len(stem) <= 1500:
        return "question text is missing or the wrong length"
    if len(options) != n_options:
        return f"needs {n_options} options, got {len(options)}"
    if any(not 1 <= len(o) <= 200 for o in options) or len({o.lower() for o in options}) != n_options:
        return "options are empty, too long or repeated"
    if answer not in LETTERS[:n_options]:
        return "no valid correct answer letter"
    if len(explanation) < 20:
        return "explanation is missing"
    if _VISUAL.search(stem) or any(_VISUAL.search(o) for o in options):
        return "refers to a picture that cannot be shown"
    if any(_VAGUE.search(o) for o in options):
        return "uses an 'all/none of the above' style option"
    return {"stem": stem, "options": options, "answer": answer, "explanation": explanation}


def _number(text: str):
    try:
        return float(text.replace(",", "").replace("$", "").replace("%", "").strip())
    except ValueError:
        return None


def arrange_options(options: list[str], answer: str, rng: random.Random) -> tuple[list[str], str]:
    """Shuffle option positions. Options that are all plain numbers go in ascending order instead, as on real papers."""
    correct = options[LETTERS.index(answer)]
    nums = [_number(o) for o in options]
    if all(v is not None for v in nums):
        order = sorted(range(len(options)), key=lambda i: nums[i])
    else:
        order = list(range(len(options)))
        rng.shuffle(order)
    shuffled = [options[i] for i in order]
    return shuffled, LETTERS[shuffled.index(correct)]


# ---------- one paper ----------
def make_paper(api, job: dict, runner=run_claude, timeout: int = 900, log=print, rng=None):
    """Returns (paper_body or None, notes). notes list why questions were rejected."""
    rng = rng or random.Random()
    n, slots = job["questions"], job["slots"]
    accepted: dict[int, dict] = {}
    notes: list[str] = []
    rejected_stems: list[str] = []
    stats = {"rounds": 0, "blind_matches": 0, "rejected": 0, "similarity_max": 0.0}
    work = Path(tempfile.mkdtemp(prefix="daily-"))
    try:
        for rnd in range(1, MAX_ROUNDS + 1):
            open_slots = [(i + 1, slots[i]) for i in range(n) if (i + 1) not in accepted]
            if not open_slots:
                break
            stats["rounds"] = rnd
            log(f"  round {rnd}: writing {len(open_slots)} question(s)")
            try:
                data = parse_json(runner(generation_prompt(job, open_slots, rejected_stems), work, timeout, tools="Read"))
            except Exception as e:
                notes.append(f"Round {rnd}: the question-writing call failed ({type(e).__name__}: {str(e)[:120]})")
                continue
            wanted = {num for num, _ in open_slots}
            fresh: dict[int, dict] = {}
            bad: set[int] = set()
            for raw in data.get("questions", []) if isinstance(data, dict) else []:
                try:
                    num = int(raw.get("slot"))
                except (TypeError, ValueError, AttributeError):
                    continue
                if num not in wanted or num in fresh:
                    continue
                q = clean_question(raw, job["options"])
                if isinstance(q, str):
                    notes.append(f"Slot {num}: {q}")
                    stats["rejected"] += 1
                    bad.add(num)
                    continue
                fresh[num] = q
            for num in sorted(wanted - set(fresh) - bad):
                notes.append(f"Slot {num}: the model did not return this question")
                stats["rejected"] += 1
            if not fresh:
                continue

            # Independent second solve. A mismatch means the answer is doubtful, so the question is thrown away.
            order = sorted(fresh)
            try:
                blind = parse_json(runner(blind_prompt([(num, fresh[num]) for num in order]), work, timeout, tools="Read"))
                solved = {int(a["number"]): str(a.get("answer") or "").strip().upper()[:1] for a in blind.get("answers", [])}
            except Exception as e:
                notes.append(f"Round {rnd}: the second solve failed ({type(e).__name__}); those questions were not used")
                solved = {}
            survivors = []
            for num in order:
                if solved.get(num) == fresh[num]["answer"]:
                    survivors.append(num)
                else:
                    stats["rejected"] += 1
                    rejected_stems.append(fresh[num]["stem"])
                    notes.append(f"Slot {num}: second solve chose {solved.get(num) or 'no answer'}, "
                                 f"the writer chose {fresh[num]['answer']}")
            # Different enough from what this learner already had, and from each other?
            if survivors:
                have = [accepted[k]["stem"] for k in sorted(accepted)]
                verdicts = api.similarity(job["learner_id"], have + [fresh[num]["stem"] for num in survivors])[len(have):]
                for num, v in zip(survivors, verdicts):
                    stats["similarity_max"] = max(stats["similarity_max"], v.get("score", 0))
                    if v.get("ok"):
                        accepted[num] = fresh[num]
                        stats["blind_matches"] += 1
                    else:
                        stats["rejected"] += 1
                        rejected_stems.append(fresh[num]["stem"])
                        notes.append(f"Slot {num}: {v.get('reason', 'too similar to an earlier question')}")
        if len(accepted) < n:
            return None, notes + [f"Only {len(accepted)} of {n} questions passed every check"]

        questions = []
        for num in range(1, n + 1):
            q, slot = accepted[num], slots[num - 1]
            options, answer = arrange_options(q["options"], q["answer"], rng)
            questions.append({"stem": q["stem"], "options": options, "answer": answer, "explanation": q["explanation"],
                              "topic": slot["topic"], "difficulty": slot["difficulty"]})
        body = {"learner_id": job["learner_id"], "exam": job["exam"], "section": job["section"],
                "for_date": job["for_date"], "title": job["title"], "request_id": job.get("request_id"),
                "questions": questions,
                "checks": {**stats, "similarity_max": round(stats["similarity_max"], 2),
                           "model": os.environ.get("CLAUDE_MODEL") or "default",
                           "made_at": datetime.now().isoformat(timespec="seconds")}}
        return body, notes
    finally:
        shutil.rmtree(work, ignore_errors=True)


def job_key(job: dict):
    return ("request", job["request_id"]) if job.get("request_id") else (job["learner_id"], job["exam"], job["section"], job["for_date"])


def process_plan(api, runner=run_claude, timeout: int = 900, log=print, rng=None, attempted: set | None = None) -> tuple[int, int]:
    """Make every paper that is due. Returns (published, failed). Jobs in `attempted` are skipped, so a
    failed paper is not retried over and over within one run."""
    attempted = attempted if attempted is not None else set()
    made = failed = 0
    for job in api.plan():
        if job_key(job) in attempted:
            continue
        attempted.add(job_key(job))
        label = f"{job['section_name']} for learner {job['learner_id']} ({job['questions']} questions)"
        notes: list[str] = []
        try:
            if job.get("request_id"):
                api.claim_request(job["request_id"])  # someone else may have taken it: then skip quietly
        except Exception as e:
            log(f"Skipping {label}: {e}")
            continue
        log(f"Making {label}")
        try:
            body, notes = make_paper(api, job, runner, timeout, log, rng)
            if body is None:
                raise RuntimeError(notes[-1])
            paper = api.publish(body)
            log(f"  published paper {paper['id']}")
            made += 1
        except Exception as e:
            failed += 1
            log(f"  NOT published: {e}")
            try:
                api.report_failure(job["learner_id"], job["exam"], job["section"], str(e), notes, job.get("request_id"))
            except Exception as e2:
                log(f"  could not tell the admin inbox: {e2}")
    return made, failed


def run_until_idle(api, runner=run_claude, timeout: int = 900, log=print, rng=None) -> tuple[int, int]:
    """Keep asking for work until there is none left, so a request added mid-run is not missed."""
    attempted: set = set()
    total_made = total_failed = 0
    while True:
        before = len(attempted)
        made, failed = process_plan(api, runner, timeout, log, rng, attempted)
        total_made, total_failed = total_made + made, total_failed + failed
        if len(attempted) == before:
            return total_made, total_failed


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--watch", action="store_true", help="keep checking every 10 minutes")
    ap.add_argument("--plan", action="store_true", help="only show what would be made")
    args = ap.parse_args()
    load_env(Path(__file__).resolve().parent / ".env")
    key = os.environ.get("GENERATOR_API_KEY", "")
    if not key:
        print("GENERATOR_API_KEY is not set. See generator/README.md.")
        return 2
    api = Api(os.environ.get("API_URL", "http://localhost:8000"), key)
    timeout = int(os.environ.get("CLAUDE_TIMEOUT", "900"))
    while True:
        try:
            if args.plan:
                for j in api.plan():
                    print(f"{j['section_name']}: learner {j['learner_id']}, {j['questions']} questions, {j['minutes']} min, {j['options']} options")
                return 0
            made, failed = run_until_idle(api, timeout=timeout)
            print(f"Done: {made} published, {failed} failed.")
        except RuntimeError as e:
            print(f"Problem: {e}")
            if not args.watch:
                return 1
        if not args.watch:
            return 1 if failed else 0
        time.sleep(600)


if __name__ == "__main__":
    sys.exit(main())
