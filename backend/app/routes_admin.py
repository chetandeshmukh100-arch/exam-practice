from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import require_admin
from .db import get_db
from .models import (Assignment, Attempt, Paper, PaperQuestion, Profile, Question)
from .schemas import (LETTERS, AssignIn, PaperImport, PaperStatusIn, ProfileIn, ProfilePatch)
from .security import hash_password
from .timeutil import iso

router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])


def _profile_out(p: Profile) -> dict:
    return {"id": p.id, "username": p.username, "name": p.name, "role": p.role, "active": p.active}


@router.get("/profiles")
def list_profiles(db: Session = Depends(get_db)):
    return [_profile_out(p) for p in db.scalars(select(Profile).order_by(Profile.id))]


@router.post("/profiles", status_code=201)
def add_profile(body: ProfileIn, db: Session = Depends(get_db)):
    p = Profile(username=body.username.lower(), name=body.name, role=body.role, active=True,
                password_hash=hash_password(body.password))
    db.add(p)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That username is already taken")
    return _profile_out(p)


@router.patch("/profiles/{profile_id}")
def patch_profile(profile_id: int, body: ProfilePatch, me: Profile = Depends(require_admin),
                  db: Session = Depends(get_db)):
    p = db.get(Profile, profile_id)
    if p is None:
        raise HTTPException(404, "Profile not found")
    if body.active is False and p.role == "admin":
        others = db.scalar(select(func.count()).select_from(Profile).where(
            Profile.role == "admin", Profile.active.is_(True), Profile.id != p.id))
        if not others:
            raise HTTPException(409, "Cannot deactivate the last active admin")
    if body.name is not None:
        p.name = body.name
    if body.active is not None:
        p.active = body.active
    if body.password is not None:
        p.password_hash = hash_password(body.password)
    db.commit()
    return _profile_out(p)


@router.post("/papers/import", status_code=201)
def import_paper(body: PaperImport, me: Profile = Depends(require_admin),
                 db: Session = Depends(get_db)):
    paper = Paper(title=body.title, exam=body.exam, section=body.section,
                  minutes=body.minutes, status="published", created_by=me.id)
    db.add(paper)
    db.flush()
    for pos, q in enumerate(body.questions, start=1):
        row = Question(stem=q.stem, options=q.options, correct_index=LETTERS.index(q.answer),
                       explanation=q.explanation, topic=q.topic, difficulty=q.difficulty)
        db.add(row)
        db.flush()
        db.add(PaperQuestion(paper_id=paper.id, position=pos, question_id=row.id))
    db.commit()
    return {"id": paper.id, "question_count": len(body.questions)}


@router.get("/papers")
def list_papers(db: Session = Depends(get_db)):
    out = []
    for p in db.scalars(select(Paper).order_by(Paper.id.desc())):
        count = db.scalar(select(func.count()).select_from(PaperQuestion)
                          .where(PaperQuestion.paper_id == p.id))
        learners = list(db.scalars(select(Assignment.learner_id)
                                   .where(Assignment.paper_id == p.id)))
        out.append({"id": p.id, "title": p.title, "exam": p.exam, "section": p.section,
                    "minutes": p.minutes, "status": p.status, "question_count": count,
                    "assigned_to": learners, "created_at": iso(p.created_at)})
    return out


@router.post("/papers/{paper_id}/assign")
def assign_paper(paper_id: int, body: AssignIn, db: Session = Depends(get_db)):
    if db.get(Paper, paper_id) is None:
        raise HTTPException(404, "Paper not found")
    for lid in set(body.learner_ids):
        learner = db.get(Profile, lid)
        if learner is None or learner.role != "learner" or not learner.active:
            raise HTTPException(422, f"Learner {lid} is not an active learner")
        exists = db.scalar(select(Assignment).where(
            Assignment.paper_id == paper_id, Assignment.learner_id == lid))
        if exists is None:
            db.add(Assignment(paper_id=paper_id, learner_id=lid))
    db.commit()
    return {"ok": True}


@router.patch("/papers/{paper_id}")
def set_paper_status(paper_id: int, body: PaperStatusIn, db: Session = Depends(get_db)):
    paper = db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(404, "Paper not found")
    paper.status = body.status
    db.commit()
    return {"id": paper.id, "status": paper.status}


@router.get("/attempts")
def list_attempts(db: Session = Depends(get_db)):
    rows = db.execute(
        select(Attempt, Paper.title, Profile.name, Profile.username)
        .join(Paper, Paper.id == Attempt.paper_id)
        .join(Profile, Profile.id == Attempt.learner_id)
        .order_by(Attempt.id.desc())).all()
    return [{"id": a.id, "paper": title, "learner": name or username, "status": a.status,
             "score": a.score, "started_at": iso(a.started_at),
             "submitted_at": iso(a.submitted_at)} for a, title, name, username in rows]
