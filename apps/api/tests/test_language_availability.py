import json
import shutil
import tempfile
import unittest
from pathlib import Path
from uuid import UUID

from fastapi.testclient import TestClient

from learni_api.app import create_app
from learni_api.auth import AuthUser, current_user
from learni_api.config import Settings
from learni_api.store import MemoryStore

CONTENT = Path(__file__).resolve().parents[3] / "content"
USER_ID = str(UUID(int=1))


class TestLanguageAvailability(unittest.TestCase):
    def client(self, content_dir: Path, app_env: str) -> TestClient:
        app = create_app(Settings(app_env=app_env, content_dir=content_dir), MemoryStore())
        app.dependency_overrides[current_user] = lambda: AuthUser(USER_ID)
        return TestClient(app)

    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.content = Path(tmp.name) / "content"
        shutil.copytree(CONTENT, self.content)
        for fixture in self.content.glob("packs/*/*.json"):
            self.set_status(fixture, "draft")

    @staticmethod
    def set_status(fixture: Path, status: str) -> None:
        payload = json.loads(fixture.read_text(encoding="utf-8"))
        fixture.write_text(json.dumps({**payload, "status": status}), encoding="utf-8")

    def test_draft_only_languages_are_not_offered_to_release_users(self):
        with self.client(self.content, "prod") as client:
            self.assertEqual(client.get("/v1/languages").json(), [])
            # Filtering the selection catalog does not remove saved-language state.
            saved = client.get("/v1/state", params={"language": "es"})
            self.assertEqual(saved.status_code, 200)
            self.assertEqual(saved.json()["learning"]["language"], "es")

        with self.client(self.content, "dev") as client:
            self.assertIn("es", [lang["code"] for lang in client.get("/v1/languages").json()])

    def test_reviewed_beginner_pack_is_offered_and_first_exercise_loads(self):
        self.set_status(self.content / "packs/es/a1_food_drink.json", "reviewed")
        with self.client(self.content, "prod") as client:
            self.assertEqual([lang["code"] for lang in client.get("/v1/languages").json()], ["es"])
            onboarding = client.post(
                "/v1/onboarding",
                json={"language": "es", "self_level": "none", "goal": "travel", "daily_goal_minutes": 10},
            )
            self.assertEqual(onboarding.status_code, 200)
            first = client.post("/v1/exercises/next", json={"language": "es"})
            self.assertEqual(first.status_code, 200)
            self.assertFalse(first.json()["test_mode"])
