"""Fix Phase 1 item 11: interview_average renamed to latest_interview_percent."""

import datetime

from app.db.session import SessionLocal
from app.models.entities import User
from app.models.platform import Interview
from tests.conftest import auth_headers, register_student


def test_latest_interview_percent_with_backward_compat_alias(client):
    h = auth_headers(register_student(client, email="indicator@example.com"))
    db = SessionLocal()
    uid = db.query(User).filter_by(email="indicator@example.com").one().id
    db.add(
        Interview(
            user_id=uid,
            category="Python",
            status="completed",
            overall_score=8.0,
            completed_at=datetime.datetime.now(datetime.UTC),
        )
    )
    db.commit()
    db.close()
    data = client.get("/api/v1/community-intelligence", headers=h).json()
    indicator = data["placement_preparation_indicator"]
    # The component is the LATEST interview score as a percent, not an average.
    assert indicator["components"]["latest_interview_percent"] == 80.0
    assert indicator["weights"]["latest_interview_percent"] == 0.2
    # Backward-compatible alias for existing API consumers.
    assert indicator["components"]["interview_average"] == 80.0
    assert indicator["weights"]["interview_average"] == 0.2
