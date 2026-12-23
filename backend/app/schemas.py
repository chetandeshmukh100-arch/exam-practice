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
        n = settings.options_per_question
        v = [o.strip() for o in v]
        if len(v) != n:
            raise ValueError(f"exactly {n} options required")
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
