"""Endpoints used only by the generator script on the home computer (header X-Generator-Key)."""
import hmac

from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from . import daily, examconfig, pages
from .config import settings
from .db import get_db
from .models import ExtractedQuestion, Paper
from .schemas import LETTERS, DailyPaperIn, ExtractionResult, FailIn, GenFailIn, SimilarityIn


def require_generator(x_generator_key: str | None = Header(default=None)) -> None:
    if not settings.generator_api_key:
        raise HTTPException(503, "Generator access is not set up (GENERATOR_API_KEY is empty)")
    if not x_generator_key or not hmac.compare_digest(x_generator_key, settings.generator_api_key):
        raise HTTPException(401, "Bad generator key")


router = APIRouter(prefix="/api/generator", dependencies=[Depends(require_generator)])


def _job(db: Session, paper_id: int, status: str) -> Paper:
    paper = db.get(Paper, paper_id)
    if paper is None or paper.kind != "pages" or paper.extract_status != status:
        raise HTTPException(409, f"Paper {paper_id} is not {status}")
    return paper


@router.get("/jobs")
def jobs(db: Session = Depends(get_db)):
    rows = db.scalars(select(Paper).where(Paper.kind == "pages", Paper.extract_status == "queued")
                      .order_by(Paper.id))
    from .models import PaperQuestion
    from sqlalchemy import func
    out = []
    for p in rows:
        n = db.scalar(select(func.count()).select_from(PaperQuestion).where(PaperQuestion.paper_id == p.id))
        out.append({"id": p.id, "title": p.title, "page_count": p.page_count, "question_count": n,
                    "options": examconfig.options_for(p.exam, p.section)})
    return out


@router.post("/jobs/{paper_id}/claim")
def claim(paper_id: int, db: Session = Depends(get_db)):
    # One atomic update, so two script runs can never take the same paper.
    done = db.execute(update(Paper).where(Paper.id == paper_id, Paper.kind == "pages",
                                          Paper.extract_status == "queued")
                      .values(extract_status="extracting", extract_error=""))
    db.commit()
    if done.rowcount != 1:
        raise HTTPException(409, "Not waiting for extraction")
    return {"ok": True}


@router.get("/jobs/{paper_id}/pages/{page}")
def job_page(paper_id: int, page: int, db: Session = Depends(get_db)):
    paper = _job(db, paper_id, "extracting")
    path = pages.page_path(paper_id, page)
    if not (1 <= page <= paper.page_count) or not path.is_file():
        raise HTTPException(404, "Page not found")
    return FileResponse(path, media_type="image/jpeg")


def _index(letter: str | None, n_options: int) -> int | None:
    if not letter:
        return None
    i = LETTERS.find(letter.strip().upper())
    return i if 0 <= i < n_options else None


@router.post("/jobs/{paper_id}/result")
def result(paper_id: int, body: ExtractionResult, db: Session = Depends(get_db)):
    paper = _job(db, paper_id, "extracting")
    for old in db.scalars(select(ExtractedQuestion).where(ExtractedQuestion.paper_id == paper_id)):
        db.delete(old)
    seen = set()
    for q in body.questions:
        if q.number in seen:
            continue  # keep the first of any duplicate number
        seen.add(q.number)
        opts = [o.strip() for o in q.options]
        db.add(ExtractedQuestion(
            paper_id=paper_id, number=q.number, stem=q.stem.strip(), options=opts,
            ai_answer=_index(q.ai_answer, len(opts)), blind_answer=_index(q.blind_answer, len(opts)),
            page=q.page if q.page and q.page <= paper.page_count else None,
            has_diagram=q.has_diagram, topic=q.topic, difficulty=q.difficulty,
            explanation=q.explanation.strip(), notes=q.notes))
    paper.extract_status = "needs_review"
    paper.extract_error = ""
    db.commit()
    return {"stored": len(seen)}


@router.post("/jobs/{paper_id}/fail")
def fail(paper_id: int, body: FailIn, db: Session = Depends(get_db)):
    paper = _job(db, paper_id, "extracting")
    paper.extract_status = "failed"
    paper.extract_error = body.reason or "The generator could not read this paper"
    db.commit()
    return {"ok": True}


# ---- daily generated papers ----
@router.get("/plan")
def plan(db: Session = Depends(get_db)):
    """Papers still to be made today. The script makes each one and posts it to /papers."""
    return daily.build_plan(db)


@router.post("/similarity")
def similarity_check(body: SimilarityIn, db: Session = Depends(get_db)):
    """Which of these new questions are too close to something the learner already had (or to each other)."""
    return {"results": daily.check_similarity(db, body.learner_id, body.stems)}


@router.post("/papers", status_code=201)
def publish_paper(body: DailyPaperIn, db: Session = Depends(get_db)):
    paper = daily.publish(db, body)
    return {"id": paper.id, "title": paper.title}


@router.post("/failures", status_code=201)
def report_failure(body: GenFailIn, db: Session = Depends(get_db)):
    daily.record_failure(db, body.learner_id, body.exam, body.section, body.reason, body.details, body.request_id)
    return {"ok": True}


@router.post("/requests/{request_id}/claim")
def claim_request(request_id: int, db: Session = Depends(get_db)):
    daily.claim_request(db, request_id)
    return {"ok": True}
