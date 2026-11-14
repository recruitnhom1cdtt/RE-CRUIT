from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.core.errors import register_error_handlers
from app.core.roles import Role, require_role
from app.main import app as real_app


def _role_app() -> TestClient:
    app = FastAPI()
    register_error_handlers(app)

    @app.post("/approve")
    def approve(role: Annotated[Role, Depends(require_role(Role.hiring_manager))]):
        return {"ok": role.value}

    @app.get("/identities")
    def identities(role: Annotated[Role, Depends(require_role(Role.hr))]):
        return {"ok": role.value}

    return TestClient(app)


def test_only_hiring_manager_can_approve():
    c = _role_app()
    assert c.post("/approve", headers={"X-Role": "hiring_manager"}).status_code == 200
    r = c.post("/approve", headers={"X-Role": "hr"})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "forbidden_role"


def test_only_hr_can_read_identities():
    c = _role_app()
    assert c.get("/identities", headers={"X-Role": "hr"}).status_code == 200
    assert c.get("/identities", headers={"X-Role": "hiring_manager"}).status_code == 403


def test_missing_or_invalid_role():
    c = _role_app()
    assert c.get("/identities").json()["error"]["code"] == "missing_role"
    assert c.get("/identities", headers={"X-Role": "admin"}).json()["error"]["code"] == "invalid_role"


def test_health_reports_status_without_secrets():
    body = TestClient(real_app).get("/api/health").json()
    assert set(body) >= {"status", "database", "pgvector", "gemini_configured", "langfuse_configured"}
    assert "api_key" not in str(body).lower()
