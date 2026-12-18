"""Lokale Passwort-Authentifizierung (Register/Login) ohne Firebase."""
from fastapi.testclient import TestClient

from learni_api.app import create_app
from learni_api.config import Settings
from learni_api.store import MemoryStore


def make_client(tmp_path):
    settings = Settings(app_env="dev", local_auth_db=tmp_path / "users.json")
    return TestClient(create_app(settings, MemoryStore()))


def test_register_then_login_and_sync(tmp_path):
    c = make_client(tmp_path)
    r = c.post("/v1/auth/register", json={"email": "Mia@Example.com", "password": "secret123"})
    assert r.status_code == 200
    token = r.json()["token"]
    assert token.startswith("dev:")
    h = {"Authorization": f"Bearer {token}"}
    assert c.post("/v1/auth/sync", json={}, headers=h).status_code == 200
    # E-Mail wird normalisiert: Login mit anderer Gross-/Kleinschreibung funktioniert
    login = c.post("/v1/auth/login", json={"email": "mia@example.com", "password": "secret123"})
    assert login.status_code == 200 and login.json()["token"] == token


def test_duplicate_email_conflict(tmp_path):
    c = make_client(tmp_path)
    body = {"email": "mia@example.com", "password": "secret123"}
    assert c.post("/v1/auth/register", json=body).status_code == 200
    assert c.post("/v1/auth/register", json=body).status_code == 409


def test_login_wrong_password_and_unknown_email(tmp_path):
    c = make_client(tmp_path)
    c.post("/v1/auth/register", json={"email": "mia@example.com", "password": "secret123"})
    assert c.post("/v1/auth/login", json={"email": "mia@example.com", "password": "wrong"}).status_code == 401
    assert c.post("/v1/auth/login", json={"email": "nobody@example.com", "password": "secret123"}).status_code == 401


def test_password_and_email_validation(tmp_path):
    c = make_client(tmp_path)
    assert c.post("/v1/auth/register", json={"email": "mia@example.com", "password": "short"}).status_code == 422
    assert c.post("/v1/auth/register", json={"email": "not-an-email", "password": "secret123"}).status_code == 422


def test_disabled_with_firebase(tmp_path):
    settings = Settings(
        app_env="dev", local_auth_db=tmp_path / "users.json",
        firebase_project_id="demo-learni", email_mfa_secret="synthetic-test-secret-longer-than-32",
    )
    c = TestClient(create_app(settings, MemoryStore()))
    assert c.post("/v1/auth/register", json={"email": "mia@example.com", "password": "secret123"}).status_code == 404
    assert c.post("/v1/auth/login", json={"email": "mia@example.com", "password": "secret123"}).status_code == 404
