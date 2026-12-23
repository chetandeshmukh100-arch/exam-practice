from datetime import datetime

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Integer, String,
                        Text, UniqueConstraint)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .timeutil import now


class Base(DeclarativeBase):
    pass


class Profile(Base):
    __tablename__ = "profiles"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(300))
    name: Mapped[str] = mapped_column(String(120), default="")
    role: Mapped[str] = mapped_column(String(10))  # admin | learner
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Question(Base):
    __tablename__ = "questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    stem: Mapped[str] = mapped_column(Text)
    options: Mapped[list] = mapped_column(JSON)
    correct_index: Mapped[int] = mapped_column(Integer)
    explanation: Mapped[str] = mapped_column(Text)
    topic: Mapped[str] = mapped_column(String(80), default="")
    difficulty: Mapped[int] = mapped_column(Integer, default=3)
    figure_page: Mapped[int | None] = mapped_column(Integer, nullable=True)  # page image shown with the question


class Paper(Base):
    __tablename__ = "papers"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    exam: Mapped[str] = mapped_column(String(40))
    section: Mapped[str] = mapped_column(String(40))
    minutes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(12), default="published")  # draft|published|pulled
    kind: Mapped[str] = mapped_column(String(10), default="questions", server_default="questions")  # questions | pages
    page_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # none | queued | extracting | needs_review | failed | approved   (scanned papers only)
    extract_status: Mapped[str] = mapped_column(String(14), default="none", server_default="none")
    # False when the admin gave no answer key: the AI works the answers out (scanned papers only)
    has_key: Mapped[bool] = mapped_column(Boolean, default=True, server_default="1")
    extract_error: Mapped[str] = mapped_column(Text, default="", server_default="")
    # manual (typed/uploaded by an admin) | generated (made by the daily script)
    origin: Mapped[str] = mapped_column(String(10), default="manual", server_default="manual")
    for_date: Mapped[str] = mapped_column(String(10), default="", server_default="")  # YYYY-MM-DD, generated papers
    target_learner_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    checks: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # what the generator verified
    created_by: Mapped[int] = mapped_column(ForeignKey("profiles.id"))  # generated papers: the first admin
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class PaperQuestion(Base):
    __tablename__ = "paper_questions"
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id"), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"))


class Assignment(Base):
    __tablename__ = "assignments"
    __table_args__ = (UniqueConstraint("paper_id", "learner_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id"), index=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("profiles.id"), index=True)


class Attempt(Base):
    __tablename__ = "attempts"
    __table_args__ = (UniqueConstraint("paper_id", "learner_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id"))
    learner_id: Mapped[int] = mapped_column(ForeignKey("profiles.id"), index=True)
    mode: Mapped[str] = mapped_column(String(10), default="real")  # real | flexible
    started_at: Mapped[datetime] = mapped_column(DateTime)
    deadline: Mapped[datetime] = mapped_column(DateTime)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(12), default="in_progress")  # in_progress|submitted|expired
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)


class AttemptAnswer(Base):
    __tablename__ = "attempt_answers"
    attempt_id: Mapped[int] = mapped_column(ForeignKey("attempts.id"), primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"), primary_key=True)
    selected: Mapped[int | None] = mapped_column(Integer, nullable=True)
    flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    seconds: Mapped[float] = mapped_column(Float, default=0.0)
    changes: Mapped[int] = mapped_column(Integer, default=0)


class ExtractedQuestion(Base):
    """What the AI read from a scanned paper. Becomes real questions only after an admin approves."""
    __tablename__ = "extracted_questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("papers.id"), index=True)
    number: Mapped[int] = mapped_column(Integer)
    stem: Mapped[str] = mapped_column(Text, default="")
    options: Mapped[list] = mapped_column(JSON)
    ai_answer: Mapped[int | None] = mapped_column(Integer, nullable=True)
    blind_answer: Mapped[int | None] = mapped_column(Integer, nullable=True)  # second, independent solve
    page: Mapped[int | None] = mapped_column(Integer, nullable=True)
    has_diagram: Mapped[bool] = mapped_column(Boolean, default=False)
    topic: Mapped[str] = mapped_column(String(80), default="")
    difficulty: Mapped[int] = mapped_column(Integer, default=3)
    explanation: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")


class DailySetting(Base):
    """Which learner gets a generated paper each day, for which section, and how long it is."""
    __tablename__ = "daily_settings"
    __table_args__ = (UniqueConstraint("learner_id", "exam", "section"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("profiles.id"), index=True)
    exam: Mapped[str] = mapped_column(String(40))
    section: Mapped[str] = mapped_column(String(40))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    questions: Mapped[int] = mapped_column(Integer, default=15)
    minutes: Mapped[int] = mapped_column(Integer, default=17)


class Notification(Base):
    """The admin inbox: new papers and failed generations."""
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(12))  # published | failed
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text, default="")
    paper_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    learner_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    read: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)


class GenerationRequest(Base):
    """An admin pressing "Generate": one paper for one learner, made by the home script."""
    __tablename__ = "generation_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    learner_id: Mapped[int] = mapped_column(ForeignKey("profiles.id"), index=True)
    exam: Mapped[str] = mapped_column(String(40))
    section: Mapped[str] = mapped_column(String(40))
    questions: Mapped[int] = mapped_column(Integer)
    minutes: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default="queued")  # queued | running | done | failed
    paper_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[int] = mapped_column(ForeignKey("profiles.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=now)
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
