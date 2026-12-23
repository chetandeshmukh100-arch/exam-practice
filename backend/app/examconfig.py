"""Exam types and sections, read from generator/exams/*.yaml (the same files the generator script uses)."""
import logging
from pathlib import Path

import yaml

from .config import settings

log = logging.getLogger("uvicorn.error")


def _exams_dir() -> Path:
    return Path(settings.exams_dir)


def _clean_section(raw: dict) -> dict | None:
    if not isinstance(raw, dict) or not raw.get("id") or raw.get("release", 1) != 1:
        return None  # later releases are listed in the file but not usable yet
    if raw.get("marking", "auto") != "auto":
        return None
    lo, hi = (raw.get("difficulty") or [2, 5])[:2]
    try:
        return {
            "id": str(raw["id"]), "name": str(raw.get("name", raw["id"])),
            "default_questions": int(raw.get("default_questions", 35)),
            "default_minutes": int(raw.get("default_minutes", 40)),
            "daily_questions": int(raw.get("daily_questions", 15)),
            "options": int(raw.get("options", settings.options_per_question)),
            "difficulty": [max(1, int(lo)), min(5, int(hi))],
            "topics": [str(t) for t in raw.get("topics", [])],
            "style": " ".join(str(raw.get("style", "")).split()),
        }
    except (TypeError, ValueError):
        return None


def load_exams() -> dict[str, dict]:
    """exam id -> {id, display_name, sections: [..usable sections..]}. Bad files are skipped with a warning."""
    out: dict[str, dict] = {}
    for path in sorted(_exams_dir().glob("*.yaml")):
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            sections = [s for s in (_clean_section(r) for r in data.get("sections", [])) if s]
            if data.get("exam") and sections:
                out[str(data["exam"])] = {"id": str(data["exam"]),
                                          "display_name": str(data.get("display_name", data["exam"])),
                                          "sections": sections}
        except Exception as e:  # a broken file must not take the app down
            log.warning("Could not read exam config %s: %s", path.name, e)
    return out


def get_section(exam: str, section: str) -> dict | None:
    e = load_exams().get(exam)
    return next((s for s in e["sections"] if s["id"] == section), None) if e else None


def options_for(exam: str, section: str) -> int:
    s = get_section(exam, section)
    return s["options"] if s else settings.options_per_question
