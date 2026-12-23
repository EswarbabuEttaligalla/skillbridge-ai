"""Fix Phase 1 item 8: adaptive learning scale separation.

topic_scores are proficiency 0-10; category score_percent is 0-100.
They were mixed in one history: topics always looked weak (<70) and a
topic sharing the category name was double-counted.
"""

import datetime

from app.db.session import SessionLocal
from app.models.entities import User
from app.models.platform import AssessmentAttempt
from tests.conftest import auth_headers, register_student


def _attempt(db, uid, category, score_percent, topic_scores, days_ago=10):
    db.add(
        AssessmentAttempt(
            user_id=uid,
            category=category,
            status="completed",
            total_questions=5,
            score_percent=score_percent,
            topic_scores=topic_scores,
            completed_at=datetime.datetime.now(datetime.UTC) - datetime.timedelta(days=days_ago),
        )
    )


def test_topic_proficiency_normalised_to_percent(client):
    h = auth_headers(register_student(client, email="adaptive@example.com"))
    db = SessionLocal()
    uid = db.query(User).filter_by(email="adaptive@example.com").one().id
    # Strong Python topic (9/10 = 90%), weak SQL topic (4/10 = 40%).
    _attempt(db, uid, "Python", 85.0, {"Python": 9.0, "SQL": 4.0})
    db.commit()
    db.close()
    data = client.get("/api/v1/learning/adaptive", headers=h).json()
    weak_topics = {w["topic"] for w in data["weak_topics"]}
    assert weak_topics == {"SQL"}, data["weak_topics"]
    sql = next(w for w in data["weak_topics"] if w["topic"] == "SQL")
    assert sql["latest_score"] == 40.0
    assert data["revise_next"]["topic"] == "SQL"
    # No double count: Python appears once in the schedule (topic history),
    # not again as the category percent.
    python_entries = [s for s in data["spaced_repetition"] if s["topic"] == "Python"]
    assert len(python_entries) == 1
    assert "90" in python_entries[0]["reason"]


def test_category_percent_not_mixed_into_topic_history(client):
    h = auth_headers(register_student(client, email="adaptive2@example.com"))
    db = SessionLocal()
    uid = db.query(User).filter_by(email="adaptive2@example.com").one().id
    # Category percent low but topic proficiency high: topic must not be
    # dragged down by the category score sharing its name.
    _attempt(db, uid, "Python", 30.0, {"Python": 9.5})
    db.commit()
    db.close()
    data = client.get("/api/v1/learning/adaptive", headers=h).json()
    assert data["weak_topics"] == [], data["weak_topics"]
