"""Exam rules: starting, saving, finishing. Server time is authoritative."""
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import timeutil
from .config import settings
from .models import (Assignment, Attempt, AttemptAnswer, Paper, PaperQuestion, Question)


def paper_questions(db: Session, paper_id: int) -> list[tuple[int, Question]]:
    rows = db.execute(
        select(PaperQuestion.position, Question)
        .join(Question, Question.id == PaperQuestion.question_id)
        .where(PaperQuestion.paper_id == paper_id)
        .order_by(PaperQuestion.position)
    ).all()
    return [(r[0], r[1]) for r in rows]


def finalise(db: Session, attempt: Attempt, expired: bool) -> Attempt:
    """Mark an attempt finished and score it. Safe to call twice."""
    if attempt.status != "in_progress":
        return attempt
    answers = {a.question_id: a for a in db.scalars(
        select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id))}
    score = 0
    for _, q in paper_questions(db, attempt.paper_id):
        a = answers.get(q.id)
        if a is not None and a.selected == q.correct_index:
            score += 1
    attempt.score = score
    attempt.submitted_at = min(timeutil.now(), attempt.deadline)
    attempt.status = "expired" if expired else "submitted"
    db.commit()
    return attempt


def rescore_paper(db: Session, paper_id: int) -> int:
    """Re-mark every finished attempt of a paper after its answer key changed.
    Returns how many scores changed. Does not commit."""
    questions = [q for _, q in paper_questions(db, paper_id)]
    changed = 0
    for attempt in db.scalars(select(Attempt).where(
            Attempt.paper_id == paper_id, Attempt.status != "in_progress")):
        picked = {a.question_id: a.selected for a in db.scalars(
            select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id))}
        score = sum(1 for q in questions if picked.get(q.id) == q.correct_index)
        if score != attempt.score:
            attempt.score = score
            changed += 1
    return changed


def settle(db: Session, attempt: Attempt) -> Attempt:
    """Auto-submit if the deadline has passed."""
    if attempt.status == "in_progress" and timeutil.now() >= attempt.deadline:
        finalise(db, attempt, expired=True)
    return attempt


def get_own_attempt(db: Session, attempt_id: int, learner_id: int) -> Attempt:
    attempt = db.get(Attempt, attempt_id)
    # 404 (not 403) so learners cannot probe for other attempts.
    if attempt is None or attempt.learner_id != learner_id:
        raise HTTPException(404, "Attempt not found")
    return settle(db, attempt)


def start_attempt(db: Session, paper_id: int, learner_id: int) -> Attempt:
    paper = db.get(Paper, paper_id)
    assigned = db.scalar(select(Assignment).where(
        Assignment.paper_id == paper_id, Assignment.learner_id == learner_id))
    if paper is None or assigned is None or paper.status != "published" or not paper.has_key:
        raise HTTPException(404, "Paper not found")
    existing = db.scalar(select(Attempt).where(
        Attempt.paper_id == paper_id, Attempt.learner_id == learner_id))
    if existing is not None:
        return settle(db, existing)
    started = timeutil.now()
    attempt = Attempt(paper_id=paper_id, learner_id=learner_id, mode="real",
                      started_at=started, deadline=started + timedelta(minutes=paper.minutes))
    db.add(attempt)
    db.commit()
    return attempt


def save_answer(db: Session, attempt: Attempt, question_id: int, selected, flagged,
                seconds_add: float) -> AttemptAnswer:
    if attempt.status != "in_progress":
        raise HTTPException(409, "This attempt is finished")
    if timeutil.now() > attempt.deadline + timedelta(seconds=settings.answer_grace_seconds):
        settle(db, attempt)
        raise HTTPException(409, "Time is up")
    questions = {q.id: q for _, q in paper_questions(db, attempt.paper_id)}
    q = questions.get(question_id)
    if q is None:
        raise HTTPException(404, "Question not in this paper")
    if selected is not None and not (0 <= selected < len(q.options)):
        raise HTTPException(422, "Option out of range")
    row = db.get(AttemptAnswer, (attempt.id, question_id))
    if row is None:
        row = AttemptAnswer(attempt_id=attempt.id, question_id=question_id,
                            selected=None, flagged=False, seconds=0.0, changes=0)
        db.add(row)
    if selected is not None and row.selected is not None and selected != row.selected:
        row.changes += 1
    if selected is not None:
        row.selected = selected
    if flagged is not None:
        row.flagged = flagged
    row.seconds += min(seconds_add, settings.max_seconds_per_save)
    db.commit()
    return row
