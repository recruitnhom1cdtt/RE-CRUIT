"""Hosted-trial extras: shared access password and tester feedback."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import sessionmaker

from app.db.models import Feedback
from app.db.session import get_db
from app.main import app, settings


@pytest.fixture
def client(test_engine):
    Session = sessionmaker(bind=test_engine, expire_on_commit=False)

    def _db():
        with Session() as db:
            yield db

    app.dependency_overrides[get_db] = _db
    with Session() as db:
        db.execute(delete(Feedback)); db.commit()
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)
    settings.access_password = None


def test_gate_blocks_api_without_password_but_not_health(client):
    settings.access_password = "matkhau-thu"
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/health").json()["access_required"] is True
    r = client.get("/api/feedback", headers={"X-Role": "hr"})
    assert r.status_code == 401 and r.json()["error"]["code"] == "access_denied"
    assert client.get("/api/feedback", headers={"X-Role": "hr", "X-Access-Key": "sai"}).status_code == 401
    assert client.get("/api/feedback", headers={"X-Role": "hr", "X-Access-Key": "matkhau-thu"}).status_code == 200


def test_no_gate_when_password_unset(client):
    settings.access_password = None
    assert client.get("/api/feedback", headers={"X-Role": "hr"}).status_code == 200


def test_feedback_saved_and_pii_rejected(client):
    h = {"X-Role": "hiring_manager"}
    ok = client.post("/api/feedback", headers=h, json={"page": "/runs/1", "rating": 4, "message": "Bảng so sánh dễ hiểu."})
    assert ok.status_code == 200
    bad = client.post("/api/feedback", headers=h, json={"page": "/", "message": "Liên hệ tôi qua a.b@example.com nhé"})
    assert bad.status_code == 400 and bad.json()["error"]["code"] == "feedback_has_pii"
    rows = client.get("/api/feedback", headers=h).json()
    assert len(rows) == 1 and rows[0]["role"] == "hiring_manager" and rows[0]["rating"] == 4
