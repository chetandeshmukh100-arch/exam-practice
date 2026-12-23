"""Daily generated papers: what to make today, the checks a finished paper must pass, and publishing it."""
import random
from datetime import date, timedelta

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from . import examconfig, similarity, timeutil
from .config import settings
from .models import (Assignment, DailySetting, GenerationRequest, Notification, Paper, PaperQuestion, Profile,
                     Question)
from .schemas import LETTERS, DailyPaperIn


def today() -> str:
    return date.today().isoformat()  # the computer's own calendar day


def default_minutes(section: dict, questions: int) -> int:
    """Time scaled from the real test: 40 minutes for 35 questions -> 17 for 15."""
    return max(1, round(section["default_minutes"] * questions / section["default_questions"]))


def slots(section: dict, count: int, seed: str, weights: dict[str, float] | None = None) -> list[dict]:
    """One {topic, difficulty} per question: topics spread out (or weighted), easy to hard."""
    rng = random.Random(seed)
    topics = section["topics"] or ["mixed"]
    weights = weights or {}
    pool: list[str] = []
    # Spread evenly; the leftover places go to random topics (or the heaviest ones when weights are given).
    for i in range(count):
        pool.append(topics[i % len(topics)])
    if weights:
        pool.sort(key=lambda t: -weights.get(t, 0))
    rng.shuffle(pool)
    lo, hi = section["difficulty"]
    out = []
    for i, topic in enumerate(pool):
        level = lo if count == 1 else lo + round((hi - lo) * i / (count - 1))
        out.append({"topic": topic, "difficulty": level})
    return out


def _learner_history(db: Session, learner_id: int) -> list[str]:
    """Question texts this learner was given recently (the 'earlier questions' to stay different from)."""
    since = timeutil.now() - timedelta(days=settings.history_days)
    rows = db.scalars(
        select(Question.stem)
        .join(PaperQuestion, PaperQuestion.question_id == Question.id)
        .join(Paper, Paper.id == PaperQuestion.paper_id)
        .join(Assignment, Assignment.paper_id == Paper.id)
        .where(Assignment.learner_id == learner_id, Paper.created_at >= since)
        .order_by(Paper.id.desc()).limit(600))
    return list(rows)


def check_similarity(db: Session, learner_id: int, stems: list[str]) -> list[dict]:
    return similarity.check_against(stems, _learner_history(db, learner_id))


def build_plan(db: Session) -> list[dict]:
    """The papers still to be made today, one per enabled learner setting."""
    exams = examconfig.load_exams()
    day = today()
    out = []
    for st in db.scalars(select(DailySetting).where(DailySetting.enabled).order_by(DailySetting.id)):
        learner = db.get(Profile, st.learner_id)
        section = next((s for s in exams.get(st.exam, {}).get("sections", []) if s["id"] == st.section), None)
        if learner is None or learner.role != "learner" or not learner.active or section is None:
            continue
        done = db.scalar(select(Paper.id).where(
            Paper.origin == "generated", Paper.target_learner_id == st.learner_id, Paper.exam == st.exam,
            Paper.section == st.section, Paper.for_date == day))
        if done is not None:  # made already (even if the admin pulled it: do not make another)
            continue
        out.append({
            "learner_id": learner.id, "exam": st.exam, "exam_name": exams[st.exam]["display_name"],
            "section": st.section, "section_name": section["name"], "style": section["style"],
            "questions": st.questions, "minutes": st.minutes, "options": section["options"],
            "for_date": day, "title": f"{section['name']} {day}",
            "slots": slots(section, st.questions, f"{learner.id}-{st.exam}-{st.section}-{day}")})
    expire_stale_requests(db)
    for r in db.scalars(select(GenerationRequest).where(GenerationRequest.status == "queued").order_by(GenerationRequest.id)):
        learner = db.get(Profile, r.learner_id)
        section = next((s for s in exams.get(r.exam, {}).get("sections", []) if s["id"] == r.section), None)
        if learner is None or not learner.active or section is None:
            r.status, r.error = "failed", "The learner or section is no longer available"
            db.commit()
            continue
        out.append({
            "request_id": r.id, "learner_id": learner.id, "exam": r.exam, "exam_name": exams[r.exam]["display_name"],
            "section": r.section, "section_name": section["name"], "style": section["style"],
            "questions": r.questions, "minutes": r.minutes, "options": section["options"],
            "for_date": day, "title": f"{section['name']} practice {day}",
            "slots": slots(section, r.questions, f"request-{r.id}")})
    return out


def expire_stale_requests(db: Session) -> None:
    """A request stuck 'running' (the script crashed or the computer slept) is marked failed after a while."""
    cutoff = timeutil.now() - timedelta(minutes=settings.stale_request_minutes)
    db.execute(update(GenerationRequest).where(GenerationRequest.status == "running", GenerationRequest.started_at < cutoff)
               .values(status="failed", error="The generator stopped before finishing this paper. Try again."))
    db.commit()


def claim_request(db: Session, request_id: int) -> None:
    """queued -> running in one step, so two script runs can never make the same paper."""
    done = db.execute(update(GenerationRequest).where(GenerationRequest.id == request_id, GenerationRequest.status == "queued")
                      .values(status="running", started_at=timeutil.now(), error=""))
    db.commit()
    if done.rowcount != 1:
        raise HTTPException(409, "This request is not waiting")


def _first_admin(db: Session) -> int:
    admin = db.scalar(select(Profile.id).where(Profile.role == "admin", Profile.active).order_by(Profile.id))
    if admin is None:
        raise HTTPException(409, "No admin account exists")
    return admin


def publish(db: Session, body: DailyPaperIn) -> Paper:
    """Re-check everything the script claims, then publish and assign the paper. Nothing is trusted."""
    learner = db.get(Profile, body.learner_id)
    if learner is None or learner.role != "learner" or not learner.active:
        raise HTTPException(422, "Not an active learner")
    section = examconfig.get_section(body.exam, body.section)
    request = None
    if body.request_id is not None:  # an admin pressed Generate: this paper answers that request
        request = db.get(GenerationRequest, body.request_id)
        if (request is None or request.status != "running" or request.learner_id != body.learner_id
                or request.exam != body.exam or request.section != body.section or section is None):
            raise HTTPException(409, "No matching generation request is running")
        expected, minutes = request.questions, request.minutes
    else:
        setting = db.scalar(select(DailySetting).where(
            DailySetting.learner_id == body.learner_id, DailySetting.exam == body.exam,
            DailySetting.section == body.section))
        if section is None or setting is None or not setting.enabled:
            raise HTTPException(422, "Daily papers are not switched on for this learner and section")
        expected, minutes = setting.questions, setting.minutes
        try:
            day = date.fromisoformat(body.for_date)
        except ValueError:
            raise HTTPException(422, "for_date must be YYYY-MM-DD")
        if abs((day - date.today()).days) > 1:
            raise HTTPException(422, "for_date must be today")
        if db.scalar(select(Paper.id).where(
                Paper.origin == "generated", Paper.target_learner_id == body.learner_id, Paper.exam == body.exam,
                Paper.section == body.section, Paper.for_date == body.for_date)):
            raise HTTPException(409, "A paper for this learner, section and day already exists")
    if len(body.questions) != expected:
        raise HTTPException(422, f"Expected {expected} questions, got {len(body.questions)}")
    for i, q in enumerate(body.questions, start=1):
        if len(q.options) != section["options"]:
            raise HTTPException(422, f"Question {i}: needs {section['options']} options")
    verdicts = check_similarity(db, body.learner_id, [q.stem for q in body.questions])
    for i, v in enumerate(verdicts, start=1):
        if not v["ok"]:
            raise HTTPException(422, f"Question {i}: {v['reason']}")

    paper = Paper(title=body.title.strip() or f"{section['name']} {body.for_date}", exam=body.exam,
                  section=body.section, minutes=minutes, status="published",
                  created_by=_first_admin(db), origin="requested" if request else "generated",
                  for_date="" if request else body.for_date, target_learner_id=body.learner_id, checks=body.checks)
    db.add(paper)
    db.flush()
    for pos, q in enumerate(body.questions, start=1):
        row = Question(stem=q.stem.strip(), options=q.options, correct_index=LETTERS.index(q.answer),
                       explanation=q.explanation.strip(), topic=q.topic, difficulty=q.difficulty)
        db.add(row)
        db.flush()
        db.add(PaperQuestion(paper_id=paper.id, position=pos, question_id=row.id))
    db.add(Assignment(paper_id=paper.id, learner_id=body.learner_id))
    if request:
        request.status, request.paper_id = "done", paper.id
    name = learner.name or learner.username
    db.add(Notification(kind="published", title=f"New paper for {name}: {paper.title}",
                        body=f"{len(body.questions)} questions, {paper.minutes} minutes. All checks passed. "
                             "You can pull it from the Papers tab.",
                        paper_id=paper.id, learner_id=learner.id))
    db.commit()
    return paper


def record_failure(db: Session, learner_id: int, exam: str, section: str, reason: str, details: list[str],
                   request_id: int | None = None) -> None:
    if request_id is not None:
        req = db.get(GenerationRequest, request_id)
        if req is not None and req.status in ("queued", "running"):
            req.status, req.error = "failed", reason[:900]
    learner = db.get(Profile, learner_id)
    name = (learner.name or learner.username) if learner else f"learner {learner_id}"
    body = reason + ("\n" + "\n".join(f"- {d}" for d in details[:30]) if details else "")
    db.add(Notification(kind="failed", title=f"No paper made today for {name} ({section})",
                        body=body[:4000], learner_id=learner_id))
    db.commit()


def is_expired(paper: Paper, has_attempt: bool) -> bool:
    """A generated paper nobody started within a couple of days is not stacked up."""
    if paper.origin != "generated" or has_attempt or not paper.for_date:
        return False
    try:
        return (date.today() - date.fromisoformat(paper.for_date)).days > settings.paper_expiry_days
    except ValueError:
        return False
