from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from .config import settings

LETTERS = "ABCDEFGH"


USERNAME = r"^[A-Za-z0-9._-]{3,32}$"


class LoginIn(BaseModel):
    username: str = Field(max_length=64)
    password: str = Field(max_length=128)


class ProfileIn(BaseModel):
    username: str = Field(pattern=USERNAME)
    name: str = Field(default="", max_length=120)
    role: Literal["admin", "learner"]
    password: str = Field(min_length=6, max_length=128)


class ProfilePatch(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    active: bool | None = None
    password: str | None = Field(default=None, min_length=6, max_length=128)


class QuestionImport(BaseModel):
    stem: str = Field(min_length=1, max_length=4000)
    options: list[str]
    answer: str  # letter, e.g. "B"
    explanation: str = Field(min_length=1, max_length=4000)
    topic: str = Field(default="", max_length=80)
    difficulty: int = Field(default=3, ge=1, le=5)

    @field_validator("options")
    @classmethod
    def _options(cls, v: list[str]) -> list[str]:
        v = [o.strip() for o in v]
        n = len(v)
        if not 3 <= n <= 6:
            raise ValueError("between 3 and 6 options required")
        if any(not o for o in v) or len(set(v)) != n:
            raise ValueError("options must be non-empty and distinct")
        return v

    @model_validator(mode="after")
    def _answer(self):
        letter = self.answer.strip().upper()
        if letter not in LETTERS[: len(self.options)]:
            raise ValueError(f"answer must be one of {LETTERS[:len(self.options)]}")
        self.answer = letter
        return self


class PaperImport(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    exam: str = Field(min_length=1, max_length=40)
    section: str = Field(min_length=1, max_length=40)
    minutes: int = Field(ge=1, le=180)
    questions: list[QuestionImport] = Field(min_length=1, max_length=100)


class AssignIn(BaseModel):
    learner_ids: list[int] = Field(min_length=1)


class PaperStatusIn(BaseModel):
    status: Literal["published", "pulled"]


class AnswerIn(BaseModel):
    selected: int | None = None
    flagged: bool | None = None
    seconds_add: float = Field(default=0, ge=0)


def _clean_options(v: list[str]) -> list[str]:
    v = [o.strip() for o in v]
    if not 2 <= len(v) <= 6:
        raise ValueError("2 to 6 options are allowed")
    if any(not o for o in v) or len(set(v)) != len(v):
        raise ValueError("options must be non-empty and distinct")
    return v


class ExtractedIn(BaseModel):
    number: int = Field(ge=1, le=300)
    stem: str = Field(default="", max_length=4000)
    options: list[str] = Field(max_length=6)
    ai_answer: str | None = Field(default=None, max_length=1)
    blind_answer: str | None = Field(default=None, max_length=1)
    page: int | None = Field(default=None, ge=1, le=200)
    has_diagram: bool = False
    topic: str = Field(default="", max_length=80)
    difficulty: int = Field(default=3, ge=1, le=5)
    explanation: str = Field(default="", max_length=4000)
    notes: str = Field(default="", max_length=1000)


class ExtractionResult(BaseModel):
    questions: list[ExtractedIn] = Field(max_length=300)


class FailIn(BaseModel):
    reason: str = Field(default="", max_length=1000)


class ApproveQuestion(BaseModel):
    position: int = Field(ge=1, le=300)
    stem: str = Field(min_length=1, max_length=4000)
    options: list[str]
    answer: str
    explanation: str = Field(min_length=1, max_length=4000)
    topic: str = Field(default="", max_length=80)
    difficulty: int = Field(default=3, ge=1, le=5)
    figure_page: int | None = Field(default=None, ge=1, le=200)

    @field_validator("options")
    @classmethod
    def _options(cls, v):
        return _clean_options(v)

    @model_validator(mode="after")
    def _answer(self):
        letter = self.answer.strip().upper()
        if letter not in LETTERS[: len(self.options)]:
            raise ValueError(f"answer must be one of {LETTERS[:len(self.options)]}")
        self.answer = letter
        return self


class ApproveIn(BaseModel):
    questions: list[ApproveQuestion] = Field(min_length=1, max_length=300)


class GeneratedQuestion(BaseModel):
    stem: str = Field(min_length=10, max_length=4000)
    options: list[str]
    answer: str
    explanation: str = Field(min_length=10, max_length=4000)
    topic: str = Field(default="", max_length=80)
    difficulty: int = Field(default=3, ge=1, le=5)

    @field_validator("options")
    @classmethod
    def _options(cls, v):
        return _clean_options(v)

    @model_validator(mode="after")
    def _answer(self):
        letter = self.answer.strip().upper()
        if letter not in LETTERS[: len(self.options)]:
            raise ValueError("answer must be one of the option letters")
        self.answer = letter
        return self


class DailyPaperIn(BaseModel):
    learner_id: int
    exam: str = Field(max_length=40)
    section: str = Field(max_length=40)
    for_date: str = Field(max_length=10)
    title: str = Field(default="", max_length=200)
    request_id: int | None = None  # set when the paper answers a Generate button press
    questions: list[GeneratedQuestion] = Field(min_length=1, max_length=100)
    checks: dict | None = None


class SimilarityIn(BaseModel):
    learner_id: int
    stems: list[str] = Field(max_length=100)


class GenFailIn(BaseModel):
    learner_id: int
    exam: str = Field(max_length=40)
    section: str = Field(max_length=40)
    reason: str = Field(max_length=1000)
    request_id: int | None = None
    details: list[str] = Field(default_factory=list, max_length=60)


class DailySettingIn(BaseModel):
    learner_id: int
    exam: str = Field(max_length=40)
    section: str = Field(max_length=40)
    enabled: bool = True
    questions: int = Field(ge=1, le=100)
    minutes: int = Field(ge=1, le=180)


class ReadIn(BaseModel):
    ids: list[int] | None = None  # None = mark everything read


class GenerateIn(BaseModel):
    learner_ids: list[int] = Field(min_length=1, max_length=10)
    exam: str = Field(max_length=40)
    section: str = Field(max_length=40)
    questions: int = Field(ge=1, le=100)
    minutes: int = Field(ge=1, le=180)
