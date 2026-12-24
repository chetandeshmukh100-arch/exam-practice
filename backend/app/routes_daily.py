"""Admin: who gets a generated paper each day, and the inbox that tells you what happened."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from . import autorun, daily, examconfig
from .auth import require_admin
from .config import settings
from .db import get_db
from .models import DailySetting, GenerationRequest, Notification, Profile
from .schemas import DailySettingIn, GenerateIn, ReadIn
from .timeutil import iso

router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])


@router.get("/daily")
def get_daily(db: Session = Depends(get_db)):
    exams = [{"id": e["id"], "name": e["display_name"], "sections": [
        {"id": s["id"], "name": s["name"], "daily_questions": s["daily_questions"], "options": s["options"],
         "minutes": daily.default_minutes(s, s["daily_questions"])} for s in e["sections"]]}
        for e in sorted(examconfig.load_exams().values(), key=lambda e: (e["id"] != "selective", e["id"]))]  # Selective first
    learners = [{"id": p.id, "name": p.name or p.username}
                for p in db.scalars(select(Profile).where(Profile.role == "learner", Profile.active).order_by(Profile.id))]
    rows = [{"learner_id": s.learner_id, "exam": s.exam, "section": s.section, "enabled": s.enabled,
             "questions": s.questions, "minutes": s.minutes} for s in db.scalars(select(DailySetting))]
    return {"exams": exams, "learners": learners, "settings": rows}


@router.put("/daily")
def put_daily(body: DailySettingIn, db: Session = Depends(get_db)):
    learner = db.get(Profile, body.learner_id)
    if learner is None or learner.role != "learner" or not learner.active:
        raise HTTPException(422, "Not an active learner")
    if examconfig.get_section(body.exam, body.section) is None:
        raise HTTPException(422, "Unknown exam or section")
    row = db.scalar(select(DailySetting).where(
        DailySetting.learner_id == body.learner_id, DailySetting.exam == body.exam,
        DailySetting.section == body.section))
    if row is None:
        row = DailySetting(learner_id=body.learner_id, exam=body.exam, section=body.section)
        db.add(row)
    row.enabled, row.questions, row.minutes = body.enabled, body.questions, body.minutes
    db.commit()
    return {"ok": True}


@router.get("/inbox")
def inbox(db: Session = Depends(get_db)):
    unread = db.scalar(select(func.count()).select_from(Notification).where(Notification.read.is_(False)))
    items = db.scalars(select(Notification).order_by(Notification.id.desc()).limit(100))
    return {"unread": unread, "items": [
        {"id": n.id, "kind": n.kind, "title": n.title, "body": n.body, "paper_id": n.paper_id,
         "read": n.read, "created_at": iso(n.created_at)} for n in items]}


@router.post("/inbox/read")
def mark_read(body: ReadIn, db: Session = Depends(get_db)):
    stmt = update(Notification).values(read=True)
    if body.ids is not None:
        stmt = stmt.where(Notification.id.in_(body.ids))
    db.execute(stmt)
    db.commit()
    return {"ok": True}


# ---- the Generate button ----
def _request_out(r: GenerationRequest, names: dict[int, str]) -> dict:
    return {"id": r.id, "learner_id": r.learner_id, "learner": names.get(r.learner_id, ""), "exam": r.exam,
            "section": r.section, "questions": r.questions, "minutes": r.minutes, "status": r.status,
            "paper_id": r.paper_id, "error": r.error, "created_at": iso(r.created_at)}


@router.post("/generate", status_code=201)
def generate(body: GenerateIn, me: Profile = Depends(require_admin), db: Session = Depends(get_db)):
    section = examconfig.get_section(body.exam, body.section)
    if section is None:
        raise HTTPException(422, "Unknown exam or section")
    learners = []
    for lid in dict.fromkeys(body.learner_ids):  # no duplicates, keep order
        learner = db.get(Profile, lid)
        if learner is None or learner.role != "learner" or not learner.active:
            raise HTTPException(422, f"Learner {lid} is not an active learner")
        learners.append(learner)
    busy = db.scalar(select(func.count()).select_from(GenerationRequest)
                     .where(GenerationRequest.status.in_(("queued", "running"))))
    if busy + len(learners) > 12:
        raise HTTPException(409, "Too many papers are already waiting. Let them finish first.")
    rows = [GenerationRequest(learner_id=l.id, exam=body.exam, section=body.section, questions=body.questions,
                              minutes=body.minutes, created_by=me.id) for l in learners]
    db.add_all(rows)
    db.commit()
    started = autorun.start()
    names = {l.id: l.name or l.username for l in learners}
    return {"requests": [_request_out(r, names) for r in rows], "generator": started}


@router.get("/generate")
def list_requests(db: Session = Depends(get_db)):
    daily.expire_stale_requests(db)
    names = {p.id: p.name or p.username for p in db.scalars(select(Profile))}
    rows = db.scalars(select(GenerationRequest).order_by(GenerationRequest.id.desc()).limit(20))
    return {"requests": [_request_out(r, names) for r in rows], "generator_running": autorun.is_running(),
            "autorun": settings.generator_autorun}
