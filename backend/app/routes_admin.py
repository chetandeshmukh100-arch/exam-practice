from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from . import examconfig, exam, pages
from .auth import require_admin
from .config import settings
from .db import get_db
from .models import (Assignment, Attempt, ExtractedQuestion, Paper, PaperQuestion, Profile, Question)
from .schemas import (LETTERS, ApproveIn, AssignIn, PaperImport, PaperStatusIn, ProfileIn, ProfilePatch)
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
                    "kind": p.kind, "page_count": p.page_count, "has_key": p.has_key,
                    "origin": p.origin, "for_date": p.for_date, "checks": p.checks, "extract_status": p.extract_status,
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


def _read_limited(f: UploadFile) -> bytes:
    data = f.file.read(settings.max_file_bytes + 1)
    if len(data) > settings.max_file_bytes:
        raise HTTPException(413, f"{f.filename}: larger than {settings.max_file_bytes // (1024 * 1024)} MB")
    return data


@router.post("/papers/upload", status_code=201)
def upload_paper(
    title: str = Form(..., min_length=1, max_length=200),
    section: str = Form(..., min_length=1, max_length=40),
    minutes: int = Form(..., ge=1, le=180),
    question_count: int = Form(..., ge=1, le=100),
    answer_key: str = Form(""),
    exam_id: str = Form("selective", max_length=40, alias="exam"),
    files: list[UploadFile] = File(...),
    me: Profile = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """A scanned or photographed paper: the pages are shown as images and answered A-D."""
    n_opts = examconfig.options_for(exam_id, section)
    key = "".join(answer_key.split()).upper()
    letters = LETTERS[:n_opts]
    has_key = key != ""  # no key: the AI works the answers out when the paper is extracted
    if has_key and len(key) != question_count:
        raise HTTPException(422, f"The answer key has {len(key)} answers but the paper has {question_count} questions")
    if any(c not in letters for c in key):
        raise HTTPException(422, f"The answer key may only use the letters {', '.join(letters)}")
    loaded, total = [], 0
    for f in files:
        data = _read_limited(f)
        total += len(data)
        if total > settings.max_upload_bytes:
            raise HTTPException(413, f"Files are larger than {settings.max_upload_bytes // (1024 * 1024)} MB in total")
        loaded.append((f.filename or "file", data))
    page_images = pages.process_uploads(loaded)  # validates everything before anything is saved

    paper = Paper(title=title.strip(), exam=exam_id, section=section, minutes=minutes,
                  status="published", created_by=me.id, kind="pages", page_count=len(page_images), has_key=has_key)
    db.add(paper)
    db.flush()
    for pos in range(1, question_count + 1):
        letter = key[pos - 1] if has_key else letters[0]  # placeholder until the AI answers
        q = Question(stem=f"Question {pos}", options=list(letters), correct_index=letters.index(letter),
                     explanation="", topic="", difficulty=3)
        db.add(q)
        db.flush()
        db.add(PaperQuestion(paper_id=paper.id, position=pos, question_id=q.id))
    try:
        pages.save_pages(paper.id, page_images)
        db.commit()
    except Exception:
        db.rollback()
        pages.remove_pages(paper.id)
        raise HTTPException(500, "Could not save the pages")
    return {"id": paper.id, "question_count": question_count, "page_count": len(page_images)}


@router.post("/papers/{paper_id}/extract")
def request_extraction(paper_id: int, db: Session = Depends(get_db)):
    paper = db.get(Paper, paper_id)
    if paper is None or paper.kind != "pages" or paper.page_count < 1:
        raise HTTPException(404, "Scanned paper not found")
    if paper.extract_status in ("extracting", "approved"):
        raise HTTPException(409, f"Extraction is already {paper.extract_status}")
    paper.extract_status = "queued"
    paper.extract_error = ""
    db.commit()
    return {"status": paper.extract_status}


@router.get("/papers/{paper_id}/extraction")
def get_extraction(paper_id: int, db: Session = Depends(get_db)):
    paper = db.get(Paper, paper_id)
    if paper is None or paper.page_count < 1:
        raise HTTPException(404, "Paper not found")
    n = db.scalar(select(func.count()).select_from(PaperQuestion).where(PaperQuestion.paper_id == paper_id))
    key = {pos: q.correct_index for pos, q in exam.paper_questions(db, paper_id)} if paper.has_key else {}
    found = {e.number: e for e in db.scalars(select(ExtractedQuestion).where(ExtractedQuestion.paper_id == paper_id))}
    items = []
    for pos in range(1, n + 1):
        e = found.get(pos)
        items.append({
            "position": pos, "found": e is not None,
            "stem": e.stem if e else "", "options": e.options if e else ["", "", "", ""],
            "admin_answer": key.get(pos), "ai_answer": e.ai_answer if e else None,
            "blind_answer": e.blind_answer if e else None, "page": e.page if e else None,
            "has_diagram": e.has_diagram if e else False, "topic": e.topic if e else "",
            "difficulty": e.difficulty if e else 3, "explanation": e.explanation if e else "",
            "notes": e.notes if e else "Not found by the AI: type it in from the page."})
    return {"status": paper.extract_status, "error": paper.extract_error, "kind": paper.kind, "has_key": paper.has_key,
            "question_count": n, "page_count": paper.page_count,
            "extra_numbers": sorted(k for k in found if k > n), "items": items}


@router.post("/papers/{paper_id}/extraction/approve")
def approve_extraction(paper_id: int, body: ApproveIn, db: Session = Depends(get_db)):
    paper = db.get(Paper, paper_id)
    if paper is None or paper.page_count < 1:
        raise HTTPException(404, "Scanned paper not found")
    if paper.extract_status != "needs_review":
        raise HTTPException(409, "Already approved" if paper.extract_status == "approved"
                            else "There is nothing to approve yet")
    rows = exam.paper_questions(db, paper_id)
    if sorted(q.position for q in body.questions) != list(range(1, len(rows) + 1)):
        raise HTTPException(422, f"Send exactly questions 1 to {len(rows)}, each once")
    if db.scalar(select(func.count()).select_from(Attempt)
                 .where(Attempt.paper_id == paper_id, Attempt.status == "in_progress")):
        raise HTTPException(409, "Someone is sitting this paper right now. Try again when they finish.")
    for item in body.questions:
        if item.figure_page is not None and item.figure_page > paper.page_count:
            raise HTTPException(422, f"Question {item.position}: page {item.figure_page} does not exist")
    by_pos = {q.position: q for q in body.questions}
    for pos, question in rows:
        item = by_pos[pos]
        question.stem = item.stem.strip()
        question.options = item.options
        question.correct_index = LETTERS.index(item.answer)
        question.explanation = item.explanation.strip()
        question.topic = item.topic
        question.difficulty = item.difficulty
        question.figure_page = item.figure_page
    paper.kind = "questions"
    paper.has_key = True
    paper.extract_status = "approved"
    db.commit()
    return {"ok": True, "questions": len(rows)}


# ---- editing the questions of a paper after it is live ----
@router.get("/papers/{paper_id}/questions")
def get_questions(paper_id: int, db: Session = Depends(get_db)):
    paper = db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(404, "Paper not found")
    if paper.kind != "questions":
        raise HTTPException(409, "This paper has not been approved as text questions yet")
    return {"title": paper.title, "page_count": paper.page_count, "items": [
        {"position": pos, "stem": q.stem, "options": q.options, "answer": LETTERS[q.correct_index],
         "explanation": q.explanation, "topic": q.topic, "difficulty": q.difficulty,
         "figure_page": q.figure_page} for pos, q in exam.paper_questions(db, paper_id)]}


@router.put("/papers/{paper_id}/questions")
def save_questions(paper_id: int, body: ApproveIn, db: Session = Depends(get_db)):
    paper = db.get(Paper, paper_id)
    if paper is None:
        raise HTTPException(404, "Paper not found")
    if paper.kind != "questions":
        raise HTTPException(409, "This paper has not been approved as text questions yet")
    rows = exam.paper_questions(db, paper_id)
    if sorted(q.position for q in body.questions) != list(range(1, len(rows) + 1)):
        raise HTTPException(422, f"Send exactly questions 1 to {len(rows)}, each once")
    if db.scalar(select(func.count()).select_from(Attempt)
                 .where(Attempt.paper_id == paper_id, Attempt.status == "in_progress")):
        raise HTTPException(409, "Someone is sitting this paper right now. Try again when they finish.")
    by_pos = {q.position: q for q in body.questions}
    for pos, question in rows:
        item = by_pos[pos]
        if len(item.options) != len(question.options):
            raise HTTPException(422, f"Question {pos}: the number of options cannot change "
                                     "(answers already given are stored by option position)")
        if item.figure_page is not None and item.figure_page > paper.page_count:
            raise HTTPException(422, f"Question {pos}: page {item.figure_page} does not exist")
    answers_changed = 0
    for pos, question in rows:
        item = by_pos[pos]
        new_index = LETTERS.index(item.answer)
        if new_index != question.correct_index:
            answers_changed += 1
        question.stem = item.stem.strip()
        question.options = item.options
        question.correct_index = new_index
        question.explanation = item.explanation.strip()
        question.topic = item.topic
        question.difficulty = item.difficulty
        question.figure_page = item.figure_page
    rescored = exam.rescore_paper(db, paper_id)
    db.commit()
    return {"ok": True, "answers_changed": answers_changed, "scores_updated": rescored}
