"""Source-linked lesson retrieval for the voice studio."""
from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

from ..guardrails import sanitize_user_text
from ..store import Store

MIN_SPOKEN_TURNS = 3
LESSON_XP = 15


def matches_objective(lesson: dict[str, Any], transcript: str) -> bool:
    spoken = unicodedata.normalize("NFKC", transcript).casefold()
    spoken = " ".join(re.findall(r"[^\W\d_]+", spoken))
    return any(re.fullmatch(pattern, spoken) for pattern in lesson.get("objective_evidence", ()))


class StudioCurriculum:
    def __init__(self, content_dir: Path, languages: set[str]):
        self.courses: dict[str, dict[str, Any]] = {}
        for path in sorted((content_dir / "curriculum").glob("*.json")):
            course = json.loads(path.read_text(encoding="utf-8"))
            code = course["language"]
            ids = [lesson["id"] for lesson in course["lessons"]]
            if code not in languages or code in self.courses or not ids or len(set(ids)) != len(ids):
                raise ValueError(f"Invalid studio course: {path.name}")
            self.courses[code] = course

    def find(self, language: str, lesson_id: str) -> dict[str, Any] | None:
        course = self.courses.get(language, {})
        return next((lesson for lesson in course.get("lessons", []) if lesson["id"] == lesson_id), None)

    def context(self, language: str, lesson: dict[str, Any], transcript: str) -> str:
        """Retrieve matching passages from the selected source unit only."""
        source = self.courses[language]["source"]
        terms = set(re.findall(r"\w+", transcript.casefold()))
        excerpts = sorted(
            lesson["passages"],
            key=lambda passage: len(terms.intersection(re.findall(r"\w+", passage.casefold()))),
            reverse=True,
        )[:3]
        return json.dumps({
            "publisher": source["publisher"], "course": source["title"],
            "source_unit": lesson["reference"], "objective": lesson["goal"]["en"],
            "retrieved_passages": excerpts,
            "target_variant": "Modern standard Croatian only. Adapt the historical source to Croatian." if language == "hr" else None,
        }, ensure_ascii=False)


def lesson_public(lesson: dict[str, Any], row: dict[str, Any], locale: str, course_url: str) -> dict[str, Any]:
    page = lesson["page"]
    source_url = lesson.get("source_url") or (f"{course_url.split('#', 1)[0]}#page={page}" if page else course_url)
    return {
        "id": lesson["id"], "title": lesson["title"][locale], "goal": lesson["goal"][locale],
        "reference": lesson["reference"], "page": page, "source_url": source_url,
        "spoken_turns": row.get("spoken_turns", 0), "completed": bool(row.get("completed_day")),
        "objective_demonstrated": row.get("verified_objective_hits", 0) > 0,
    }


def studio_feedback(rows: list[dict[str, Any]]) -> list[str]:
    counts: Counter[str] = Counter()
    for row in rows:
        for skill in ("vocabulary", "grammar", "comprehension"):
            counts[skill] += row.get(skill + "_notes", 0)
    return [skill for skill, count in counts.most_common() if count > 0]


def learner_context(store: Store, uid: str, language: str, lesson: dict[str, Any], spoken: str) -> dict[str, Any]:
    """Select short, language-specific learning facts and matching notes for one learner."""
    rows = store.select("studio_progress", user_id=uid, language=language)
    current = next((row for row in rows if row["lesson_id"] == lesson["id"]), {})
    terms = sanitize_user_text(f"{lesson['goal']['en']} {spoken}", 450)
    return {
        "current_lesson": {
            "spoken_turns": current.get("spoken_turns", 0),
            "objective_demonstrated": current.get("verified_objective_hits", 0) > 0,
            "practice_focus": studio_feedback([current]),
        },
        "completed_lessons": sum(bool(row.get("completed_day")) for row in rows),
        "prior_practice_focus": studio_feedback(rows),
        "relevant_notes": store.find_studio_notes(uid, language, terms),
    }
