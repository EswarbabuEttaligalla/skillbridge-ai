"""Phase 5 adaptive learning."""

import datetime

from app.db.session import SessionLocal
from app.models.entities import User
from app.models.platform import AssessmentAttempt
from tests.conftest import auth_headers, register_student


def test_adaptive_weak_topics_and_schedule(client):
    h = auth_headers(register_student(client))
    db = SessionLocal()
    user = db.query(User).filter_by(email="student@example.com").one()
    db.add(
        AssessmentAttempt(
            user_id=user.id,
            category="Python",
            status="completed",
            total_questions=10,
            score_percent=40.0,
            # topic_scores are proficiency 0-10 (Python 4/10 weak, SQL 9/10 strong)
            topic_scores={"Python": 4.0, "SQL": 9.0},
            completed_at=datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=10),
        )
    )
    db.commit()
    db.close()
    res = client.get("/api/v1/learning/adaptive", headers=h)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["revise_next"]["topic"] == "Python"
    assert any(s["topic"] == "Python" and s["overdue"] for s in data["spaced_repetition"])
    assert "never modified" in data["note"]
    assert client.get("/api/v1/learning/adaptive").status_code == 401
