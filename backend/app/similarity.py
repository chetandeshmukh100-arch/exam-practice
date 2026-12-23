"""Is a new question too close to an earlier one? Used for generated papers (rules in docs/requirements.md, open question 3)."""
import re
from difflib import SequenceMatcher

from .config import settings

_NUMBER = re.compile(r"\d+(?:[.,:/]\d+)*")
_NAME = re.compile(r"(?<![.!?]\s)(?<!^)\b[A-Z][a-z]{2,}\b")  # a capital word that does not start a sentence
_SPACES = re.compile(r"\s+")


def normalise(text: str) -> str:
    """Lower case, no punctuation, single spaces."""
    return _SPACES.sub(" ", re.sub(r"[^\w\s]", " ", text.lower())).strip()


def template(text: str) -> str:
    """The question with its numbers and names blanked out, so 'Mia has 12 apples' matches 'Sam has 30 pears'."""
    return normalise(_NAME.sub("@", _NUMBER.sub("#", text)))


def _ratio(a: str, b: str) -> float:
    sm = SequenceMatcher(None, a, b, autojunk=False)
    if sm.real_quick_ratio() < 0.5 or sm.quick_ratio() < 0.5:
        return 0.0
    return sm.ratio()


def compare(new: str, old: str) -> tuple[str | None, float]:
    """(reason, score). reason is None when the two questions are different enough."""
    score = _ratio(normalise(new), normalise(old))
    if score > settings.similarity_threshold:
        return "too similar to an earlier question", score
    tscore = _ratio(template(new), template(old))
    if tscore >= 0.9:
        return "same question with only the numbers or names changed", tscore
    return None, score


def check_against(candidates: list[str], history: list[str]) -> list[dict]:
    """One result per candidate. A candidate is also compared with the candidates before it."""
    results = []
    for i, text in enumerate(candidates):
        verdict = {"ok": True, "reason": "", "score": 0.0}
        for other in list(history) + candidates[:i]:
            reason, score = compare(text, other)
            verdict["score"] = max(verdict["score"], round(score, 2))
            if reason:
                verdict.update(ok=False, reason=reason)
                break
        results.append(verdict)
    return results
