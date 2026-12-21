import os
import sys

os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("EXPOSE_DEV_TOKENS", "true")
os.environ.setdefault("DATABASE_URL", "sqlite:///./test_skillbridge.db")
os.environ.setdefault("JWT_SECRET", "test-secret-at-least-32-characters-long!!")
os.environ.setdefault("AUTH_RATE_LIMIT_PER_MINUTE", "1000")

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.db.session import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.models.entities import Role  # noqa: E402
from app.services import core as svc  # noqa: E402


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with TestClient(app) as test_client:
        yield test_client
    Base.metadata.drop_all(bind=engine)


@pytest.fixture()
def admin_headers(client):
    db = SessionLocal()
    admin = svc.create_user(
        db,
        email="admin@skillbridge.example.com",
        password="GranitePeak88!",
        full_name="Platform Admin",
        role=Role.platform_admin,
    )
    admin.is_email_verified = True
    db.commit()
    db.close()
    res = client.post(
        "/api/v1/auth/login", json={"email": "admin@skillbridge.example.com", "password": "GranitePeak88!"}
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def register_student(
    client, email="student@example.com", password="RiverStone42!", name="Test Student", institution_code=None
):
    payload = {"email": email, "password": password, "full_name": name}
    if institution_code:
        payload["institution_code"] = institution_code
    res = client.post("/api/v1/auth/register", json=payload)
    assert res.status_code == 201, res.text
    return res.json()


def auth_headers(token_body):
    return {"Authorization": f"Bearer {token_body['access_token']}"}
