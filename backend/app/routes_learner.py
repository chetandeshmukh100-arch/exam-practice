from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import daily, exam, pages, timeutil
from .auth import current_profile, require_learner
from .db import get_db
from .models import Assignment, Attempt, AttemptAnswer, Paper, PaperQuestion, Profile, Question
from .schemas import AnswerIn
from .timeutil import iso

router = APIRouter(prefix="/api")


@router.get("/health")
def health():
    return {"ok": True}


@router.get("/me")
def me(p: Profile = Depends(current_profile)):
    return {"id": p.id, "username": p.username, "name": p.name, "role": p.role}


@router.get("/papers")
def my_papers(p: Profile = Depends(require_learner), db: Session = Depends(get_db)):
    papers = db.scalars(select(Paper).join(Assignment, Assignment.paper_id == Paper.id)
                        .where(Assignment.learner_id == p.id, Paper.status == "published",
                                Paper.has_key)  # no key yet = not ready to sit
                        .order_by(Paper.id.desc())).all()
    out = []
    for paper in papers:
        attempt = db.scalar(select(Attempt).where(
            Attempt.paper_id == paper.id, Attempt.learner_id == p.id))
        if daily.is_expired(paper, attempt is not None):
            continue
        if attempt is not None:
            exam.settle(db, attempt)
        count = db.scalar(select(func.count()).select_from(PaperQuestion)
                          .where(PaperQuestion.paper_id == paper.id))
        out.append({"id": paper.id, "title": paper.title, "section": paper.section,
                    "minutes": paper.minutes, "question_count": count,
                    "attempt_id": attempt.id if attempt else None,
                    "attempt_status": attempt.status if attempt else None,
                    "score": attempt.score if attempt else None})
    return out


@router.post("/papers/{paper_id}/start")
def start(paper_id: int, p: Profile = Depends(require_learner), db: Session = Depends(get_db)):
    attempt = exam.start_attempt(db, paper_id, p.id)
    return {"attempt_id": attempt.id, "status": attempt.status}


@router.get("/attempts/{attempt_id}")
def attempt_state(attempt_id: int, p: Profile = Depends(require_learner),
                  db: Session = Depends(get_db)):
    attempt = exam.get_own_attempt(db, attempt_id, p.id)
    paper = db.get(Paper, attempt.paper_id)
    base = {"id": attempt.id, "status": attempt.status, "mode": attempt.mode,
            "paper": {"id": paper.id, "title": paper.title, "section": paper.section,
                      "minutes": paper.minutes, "kind": paper.kind, "page_count": paper.page_count},
            "started_at": iso(attempt.started_at), "deadline": iso(attempt.deadline),
            "server_now": iso(timeutil.now())}
    if attempt.status != "in_progress":
        return {**base, "questions": []}
    answers = {a.question_id: a for a in db.scalars(
        select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id))}
    questions = []
    for pos, q in exam.paper_questions(db, attempt.paper_id):
        a = answers.get(q.id)
        # Never include correct_index or explanation while the attempt is running.
        questions.append({"id": q.id, "position": pos, "stem": q.stem, "options": q.options,
                          "selected": a.selected if a else None,
                          "flagged": a.flagged if a else False,
                          "seconds": a.seconds if a else 0, "figure_page": q.figure_page})
    return {**base, "questions": questions}


@router.put("/attempts/{attempt_id}/answers/{question_id}")
def save_answer(attempt_id: int, question_id: int, body: AnswerIn,
                p: Profile = Depends(require_learner), db: Session = Depends(get_db)):
    attempt = exam.get_own_attempt(db, attempt_id, p.id)
    row = exam.save_answer(db, attempt, question_id, body.selected, body.flagged,
                           body.seconds_add)
    return {"question_id": question_id, "selected": row.selected, "flagged": row.flagged}


@router.post("/attempts/{attempt_id}/submit")
def submit(attempt_id: int, p: Profile = Depends(require_learner),
           db: Session = Depends(get_db)):
    attempt = exam.get_own_attempt(db, attempt_id, p.id)
    exam.finalise(db, attempt, expired=False)
    return {"status": attempt.status, "score": attempt.score}


@router.get("/attempts/{attempt_id}/result")
def result(attempt_id: int, p: Profile = Depends(current_profile),
           db: Session = Depends(get_db)):
    attempt = db.get(Attempt, attempt_id)
    if attempt is None or (p.role != "admin" and attempt.learner_id != p.id):
        raise HTTPException(404, "Attempt not found")
    exam.settle(db, attempt)
    if attempt.status == "in_progress":
        raise HTTPException(409, "Finish the paper to see results")
    paper = db.get(Paper, attempt.paper_id)
    answers = {a.question_id: a for a in db.scalars(
        select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id))}
    items = []
    for pos, q in exam.paper_questions(db, attempt.paper_id):
        a = answers.get(q.id)
        items.append({"position": pos, "stem": q.stem, "options": q.options,
                      "selected": a.selected if a else None, "correct_index": q.correct_index,
                      "correct": bool(a and a.selected == q.correct_index),
                      "explanation": q.explanation, "topic": q.topic,
                      "seconds": a.seconds if a else 0, "flagged": a.flagged if a else False,
                      "changes": a.changes if a else 0, "figure_page": q.figure_page})
    used = (attempt.submitted_at - attempt.started_at).total_seconds()
    return {"id": attempt.id, "status": attempt.status, "paper_title": paper.title,
            "score": attempt.score, "total": len(items), "seconds_used": used,
            "minutes_allowed": paper.minutes, "paper_id": paper.id,
            "page_count": paper.page_count, "questions": items}


@router.get("/papers/{paper_id}/pages/{page}")
def paper_page(paper_id: int, page: int, p: Profile = Depends(current_profile),
               db: Session = Depends(get_db)):
    paper = db.get(Paper, paper_id)
    if paper is None or paper.page_count < 1 or not (1 <= page <= paper.page_count):
        raise HTTPException(404, "Page not found")
    if p.role != "admin":
        # A learner may view pages only once they have started this paper.
        started = db.scalar(select(Attempt).where(Attempt.paper_id == paper_id, Attempt.learner_id == p.id))
        assigned = db.scalar(select(Assignment).where(Assignment.paper_id == paper_id, Assignment.learner_id == p.id))
        if started is None or assigned is None or paper.status != "published":
            raise HTTPException(404, "Page not found")
        if paper.kind != "pages":
            # Once questions are text, only the pages used as figures stay visible
            # (other pages may hold the answer key).
            figure = db.scalar(select(Question.id).join(PaperQuestion, PaperQuestion.question_id == Question.id)
                               .where(PaperQuestion.paper_id == paper_id, Question.figure_page == page))
            if figure is None:
                raise HTTPException(404, "Page not found")
    path = pages.page_path(paper_id, page)
    if not path.is_file():
        raise HTTPException(404, "Page not found")
    return FileResponse(path, media_type="image/jpeg",
                        headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})
