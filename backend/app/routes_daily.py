"""Admin: who gets a generated paper each day, and the inbox that tells you what happened."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from . import daily, examconfig
from .auth import require_admin
from .db import get_db
from .models import DailySetting, Notification, Profile
from .schemas import DailySettingIn, ReadIn
from .timeutil import iso

router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])


@router.get("/daily")
def get_daily(db: Session = Depends(get_db)):
    exams = [{"id": e["id"], "name": e["display_name"], "sections": [
        {"id": s["id"], "name": s["name"], "daily_questions": s["daily_questions"], "options": s["options"],
         "minutes": daily.default_minutes(s, s["daily_questions"])} for s in e["sections"]]}
        for e in examconfig.load_exams().values()]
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
