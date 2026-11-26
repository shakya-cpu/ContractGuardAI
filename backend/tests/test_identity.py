from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.dependencies import get_db
from app.db.session import Base
from app.main import app
from app.models.identity import User


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Generator[TestClient, None, None]:
    monkeypatch.setenv("AUTH_SECRET", "test-secret-value-that-is-long-enough-for-unit-tests-123456")
    monkeypatch.setenv("ENABLE_DEV_BOOTSTRAP", "false")
    monkeypatch.setenv("EMBEDDING_PROVIDER", "development")
    monkeypatch.setenv("STORAGE_ROOT", str(tmp_path / "private-storage"))
    get_settings.cache_clear()
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)

    def override_db() -> Generator[Session, None, None]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db] = override_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()
    get_settings.cache_clear()


def seed_user(role: str = "ADMIN") -> None:
    # Tests use the request-scoped engine installed in the app dependency override.
    db_factory = app.dependency_overrides[get_db]
    generator = db_factory()
    db = next(generator)
    db.add(User(email="admin@example.com", password_hash=hash_password("a-secure-test-password"), role=role))
    db.commit()
    try:
        next(generator)
    except StopIteration:
        pass


def test_login_me_and_logout_revokes_session(client: TestClient) -> None:
    seed_user()
    response = client.post("/api/v1/auth/login", json={"email": "ADMIN@example.com", "password": "a-secure-test-password"})
    assert response.status_code == 200
    token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["role"] == "ADMIN"

    logout = client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 204
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_reviewer_cannot_access_admin_user_list(client: TestClient) -> None:
    seed_user(role="REVIEWER")
    token_response = client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": "a-secure-test-password"})
    token = token_response.json()["access_token"]
    response = client.get("/api/v1/users", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 403


def test_dev_bootstrap_is_disabled_by_default(client: TestClient) -> None:
    response = client.post("/api/v1/auth/dev-bootstrap")
    assert response.status_code == 404


def test_admin_user_changes_are_audited(client: TestClient) -> None:
    seed_user()
    token_response = client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": "a-secure-test-password"})
    headers = {"Authorization": f"Bearer {token_response.json()['access_token']}"}
    created = client.post(
        "/api/v1/users",
        headers=headers,
        json={"email": "reviewer@example.com", "password": "another-secure-password", "role": "REVIEWER"},
    )
    assert created.status_code == 201
    changed = client.patch(f"/api/v1/users/{created.json()['id']}", headers=headers, json={"is_active": False})
    assert changed.status_code == 200
    assert changed.json()["is_active"] is False
    events = client.get("/api/v1/audit/events", headers=headers)
    assert events.status_code == 200
    assert {event["event_type"] for event in events.json()} >= {"user.created", "user.updated"}


def test_last_active_admin_cannot_be_disabled(client: TestClient) -> None:
    seed_user()
    token_response = client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": "a-secure-test-password"})
    headers = {"Authorization": f"Bearer {token_response.json()['access_token']}"}
    response = client.patch("/api/v1/users/1", headers=headers, json={"is_active": False})
    assert response.status_code == 409


def test_api_client_credentials_issue_revocable_scoped_jwt(client: TestClient) -> None:
    seed_user()
    user_token = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "a-secure-test-password"},
    ).json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {user_token}"}

    created = client.post(
        "/api/v1/api-clients",
        headers=admin_headers,
        json={"name": "Procurement sync", "scopes": ["contracts:read", "reviews:create"]},
    )
    assert created.status_code == 201
    client_data = created.json()
    client_id, client_secret = client_data["client_id"], client_data["client_secret"]
    assert client_secret
    assert "client_secret" not in client.get("/api/v1/api-clients", headers=admin_headers).json()[0]

    token_response = client.post(
        "/api/v1/auth/token",
        data={"grant_type": "client_credentials", "client_id": client_id, "client_secret": client_secret, "scope": "contracts:read"},
    )
    assert token_response.status_code == 200
    assert token_response.json()["scope"] == "contracts:read"
    api_headers = {"Authorization": f"Bearer {token_response.json()['access_token']}"}
    identity = client.get("/api/v1/auth/client/me", headers=api_headers)
    assert identity.status_code == 200
    assert identity.json() == {"client_id": client_id, "name": "Procurement sync", "scopes": ["contracts:read"]}

    not_allowed = client.post(
        "/api/v1/auth/token",
        data={"grant_type": "client_credentials", "client_id": client_id, "client_secret": client_secret, "scope": "playbooks:read"},
    )
    assert not_allowed.status_code == 400

    revoked = client.post(f"/api/v1/api-clients/{client_data['id']}/revoke", headers=admin_headers)
    assert revoked.status_code == 200
    assert client.get("/api/v1/auth/client/me", headers=api_headers).status_code == 401


def test_swagger_declares_client_credentials_flow(client: TestClient) -> None:
    schema = client.get("/openapi.json").json()
    flow = schema["components"]["securitySchemes"]["ApiClientCredentials"]["flows"]["clientCredentials"]
    assert flow["tokenUrl"] == "/api/v1/auth/token"
    assert "contracts:read" in flow["scopes"]
    security = schema["paths"]["/api/v1/auth/client/me"]["get"]["security"]
    assert {"ApiClientCredentials": []} in security


def test_playbook_versions_are_private_immutable_and_single_active(client: TestClient) -> None:
    seed_user()
    admin_token = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "a-secure-test-password"},
    ).json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    created = client.post("/api/v1/playbooks", headers=admin_headers, json={"name": "NDA Playbook", "description": "Standard NDA terms"})
    assert created.status_code == 201
    playbook_id = created.json()["id"]

    first_upload = client.post(
        f"/api/v1/playbooks/{playbook_id}/versions",
        headers=admin_headers,
        files={"file": ("../../nda-v1.md", b"# Confidentiality\n\nKeep all confidential information protected for five years.", "text/markdown")},
    )
    assert first_upload.status_code == 201
    first = first_upload.json()
    assert first["version_number"] == 1
    assert first["original_filename"] == "nda-v1.md"
    assert first["extraction_status"] == "not_started"

    second_upload = client.post(
        f"/api/v1/playbooks/{playbook_id}/versions",
        headers=admin_headers,
        files={"file": ("nda-v2.txt", b"Second version", "text/plain")},
    )
    assert second_upload.status_code == 201
    second = second_upload.json()
    assert second["version_number"] == 2

    assert client.post(f"/api/v1/playbooks/{playbook_id}/versions/{first['id']}/activate", headers=admin_headers).status_code == 409
    first_extract = client.post(f"/api/v1/playbooks/{playbook_id}/versions/{first['id']}/extract", headers=admin_headers)
    assert first_extract.status_code == 200
    assert first_extract.json()["extraction_status"] == "completed"
    assert first_extract.json()["rule_count"] == 1
    assert first_extract.json()["chunk_count"] >= 1
    first_rules = client.get(f"/api/v1/playbooks/{playbook_id}/versions/{first['id']}/rules", headers=admin_headers)
    assert first_rules.json()[0]["section"] == "Confidentiality"
    first_chunks = client.get(f"/api/v1/playbooks/{playbook_id}/versions/{first['id']}/chunks", headers=admin_headers)
    assert first_chunks.json()[0]["source_section"] == "Confidentiality"

    second_extract = client.post(f"/api/v1/playbooks/{playbook_id}/versions/{second['id']}/extract", headers=admin_headers)
    assert second_extract.json()["extraction_status"] == "completed"

    assert client.post(f"/api/v1/playbooks/{playbook_id}/versions/{first['id']}/activate", headers=admin_headers).status_code == 200
    assert client.post(f"/api/v1/playbooks/{playbook_id}/versions/{second['id']}/activate", headers=admin_headers).status_code == 200
    listed = client.get("/api/v1/playbooks", headers=admin_headers).json()
    assert [version["status"] for version in listed[0]["versions"]] == ["inactive", "active"]

    reviewer = User(email="reviewer@example.com", password_hash=hash_password("reviewer-test-password"), role="REVIEWER")
    db_generator = app.dependency_overrides[get_db]()
    db = next(db_generator)
    db.add(reviewer)
    db.commit()
    try:
        next(db_generator)
    except StopIteration:
        pass
    reviewer_token = client.post(
        "/api/v1/auth/login",
        json={"email": "reviewer@example.com", "password": "reviewer-test-password"},
    ).json()["access_token"]
    reviewer_headers = {"Authorization": f"Bearer {reviewer_token}"}
    reviewer_view = client.get("/api/v1/playbooks", headers=reviewer_headers).json()
    assert len(reviewer_view) == 1 and len(reviewer_view[0]["versions"]) == 1
    assert reviewer_view[0]["versions"][0]["status"] == "active"
    assert client.get(f"/api/v1/playbooks/{playbook_id}/versions/{second['id']}/rules", headers=reviewer_headers).status_code == 200
    assert client.get(f"/api/v1/playbooks/{playbook_id}/versions/{first['id']}/rules", headers=reviewer_headers).status_code == 404
    assert client.get(f"/api/v1/playbooks/{playbook_id}/versions/{first['id']}/file", headers=reviewer_headers).status_code == 404
    downloaded = client.get(f"/api/v1/playbooks/{playbook_id}/versions/{second['id']}/file", headers=reviewer_headers)
    assert downloaded.status_code == 200 and downloaded.content == b"Second version"

    assert client.delete(f"/api/v1/playbooks/{playbook_id}", headers=admin_headers).status_code == 409
    assert client.post(f"/api/v1/playbooks/{playbook_id}/versions/{second['id']}/deactivate", headers=admin_headers).status_code == 200
    assert client.delete(f"/api/v1/playbooks/{playbook_id}", headers=admin_headers).status_code == 204


def test_playbook_upload_rejects_unsupported_or_fake_documents(client: TestClient) -> None:
    seed_user()
    admin_token = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "a-secure-test-password"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {admin_token}"}
    playbook_id = client.post("/api/v1/playbooks", headers=headers, json={"name": "Security policy"}).json()["id"]
    unsupported = client.post(
        f"/api/v1/playbooks/{playbook_id}/versions",
        headers=headers,
        files={"file": ("payload.exe", b"binary", "application/octet-stream")},
    )
    assert unsupported.status_code == 415
    invalid_pdf = client.post(
        f"/api/v1/playbooks/{playbook_id}/versions",
        headers=headers,
        files={"file": ("policy.pdf", b"not a pdf", "application/pdf")},
    )
    assert invalid_pdf.status_code == 400


def test_playbook_extraction_failure_is_reported_and_retryable(client: TestClient) -> None:
    seed_user()
    token = client.post("/api/v1/auth/login", json={"email": "admin@example.com", "password": "a-secure-test-password"}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    playbook_id = client.post("/api/v1/playbooks", headers=headers, json={"name": "Scanned policy"}).json()["id"]
    uploaded = client.post(
        f"/api/v1/playbooks/{playbook_id}/versions",
        headers=headers,
        files={"file": ("scan.pdf", b"%PDF-1.7\nnot a complete PDF document", "application/pdf")},
    )
    assert uploaded.status_code == 201
    version_id = uploaded.json()["id"]
    failed = client.post(f"/api/v1/playbooks/{playbook_id}/versions/{version_id}/extract", headers=headers)
    assert failed.status_code == 200
    assert failed.json()["extraction_status"] == "failed"
    assert failed.json()["error_message"]
    assert client.get(f"/api/v1/playbooks/{playbook_id}/versions/{version_id}/status", headers=headers).json()["extraction_status"] == "failed"
