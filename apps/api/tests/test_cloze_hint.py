from datetime import UTC, datetime
from pathlib import Path
from unittest import TestCase

from learni_api.content import ContentLibrary
from learni_api.engine.fsrs import Card
from learni_api.engine.orchestrator import Orchestrator


class TestClozeHint(TestCase):
    def build(self, *, ui_lang="de", accuracy=0.5, lapses=0, grammar=True):
        now = datetime(2026, 9, 29, 12, tzinfo=UTC)
        lib = ContentLibrary(Path(__file__).resolve().parents[3] / "content", allow_draft=True)
        _, item = next((p, i) for p, i in lib.items("es", "A1") if i["lemma"] == "café")
        skills = dict.fromkeys(("listening", "speaking", "vocabulary", "grammar"), 1.0)
        skills["grammar" if grammar else "vocabulary"] = 0.0
        return Orchestrator(lib).build(
            user_id="test", language="es", level="A1", skills=skills,
            cards={item["item_id"]: Card(reps=2, due=now, last_review=now, lapses=lapses)},
            recent=[], now=now, seq=0, ui_lang=ui_lang, accuracy=accuracy,
        )

    def test_low_accuracy_gives_grammar_cue_without_changing_answer(self):
        exercise = self.build()
        self.assertEqual(exercise["type"], "fill_blank")
        self.assertEqual(exercise["content"]["sentence_with_blank"], "Yo ___ un café.")
        self.assertEqual(exercise["expected_answer"], "quiero")
        self.assertEqual(exercise["prompt"]["hint"], "Tipp: Welche Form passt zum Subjekt?")

    def test_lapse_gives_english_grammar_cue(self):
        exercise = self.build(ui_lang="en", accuracy=1.0, lapses=1)
        self.assertEqual(exercise["prompt"]["hint"], "Hint: Which form matches the subject?")

    def test_no_hint_when_not_needed(self):
        self.assertIsNone(self.build(accuracy=1.0)["prompt"]["hint"])

    def test_vocabulary_hint_is_unchanged(self):
        exercise = self.build(grammar=False)
        self.assertEqual(exercise["type"], "multiple_choice")
        self.assertEqual(exercise["prompt"]["hint"], "Tipp: c…")
