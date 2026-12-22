"""Phase 3 interview coach evaluation cases."""

from app.services.intelligence import evaluate_answer_semantic
from tests.conftest import auth_headers, register_student

CONCEPTS = ["caching", "database", "scalability"]


def test_semantic_synonyms_and_missing():
    strong = evaluate_answer_semantic(
        CONCEPTS,
        "First, I add a Redis in-memory cache, then index the Postgres database "
        "tables, because horizontal scale with a load balancer handles growth. "
        "For example, this cut latency in my project.",
    )
    assert set(strong["matched_concepts"]) == set(CONCEPTS)
    assert strong["overall"] >= 7
    weak = evaluate_answer_semantic(CONCEPTS, "I would just make it faster somehow.")
    assert weak["missing_concepts"] == CONCEPTS
    assert weak["follow_up_questions"] and weak["improvement_suggestions"]
    assert "not proof of understanding" in weak["rubric_note"]


def test_coach_endpoint_and_no_verified_creation(client):
    h = auth_headers(register_student(client))
    start = client.post(
        "/api/v1/interviews",
        json={"category": "Backend Development", "difficulty": "easy"},
        headers=h,
    )
    assert start.status_code == 201, start.text
    interview = start.json()
    for q in interview["questions"]:
        res = client.post(
            f"/api/v1/interviews/{interview['id']}/answers",
            json={
                "question_id": q["id"],
                "answer": "First, use caching and a database index, because it scales. For example Redis.",
            },
            headers=h,
        )
        assert res.status_code == 200, res.text
    coach = client.get("/api/v1/interviews/coach", headers=h)
    assert coach.status_code == 200 and coach.json()["sessions"] == 1
    gap = client.get("/api/v1/skills/gap?role=Backend%20Developer", headers=h)
    if gap.status_code == 200:
        assert all(i["verified_proficiency"] is None for i in gap.json()["items"]), (
            "interview must not create verified proficiency"
        )
