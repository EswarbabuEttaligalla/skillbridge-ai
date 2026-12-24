"""Fix Phase 1 item 4: assessment integrity."""

from app.db.session import SessionLocal
from app.models.platform import AssessmentQuestion
from tests.conftest import auth_headers, register_student


def _start(client, h, category="Python", total=5):
    res = client.post(
        "/api/v1/assessments/attempts", headers=h, json={"category": category, "total_questions": total}
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_answers_bound_to_served_questions(client):
    h = auth_headers(register_student(client, email="served@example.com"))
    attempt = _start(client, h)
    # Answering a question that was never served in this attempt is rejected,
    # even though it belongs to the same category.
    db = SessionLocal()
    question = (
        db.query(AssessmentQuestion)
        .filter_by(category="Python")
        .order_by(AssessmentQuestion.prompt)
        .first()
    )
    qid = str(question.id)
    db.close()
    res = client.post(
        f"/api/v1/assessments/attempts/{attempt['id']}/answers",
        headers=h,
        json={"question_id": qid, "answer": "x"},
    )
    assert res.status_code == 422, res.text
    # The served question can be answered, and re-fetching next returns the
    # same unanswered served question.
    nxt = client.get(f"/api/v1/assessments/attempts/{attempt['id']}/next", headers=h).json()
    nxt2 = client.get(f"/api/v1/assessments/attempts/{attempt['id']}/next", headers=h).json()
    assert nxt["question"]["id"] == nxt2["question"]["id"]
    ok = client.post(
        f"/api/v1/assessments/attempts/{attempt['id']}/answers",
        headers=h,
        json={"question_id": nxt["question"]["id"], "answer": "x"},
    )
    assert ok.status_code == 200, ok.text


def test_retake_limit_three_per_category_per_day(client):
    h = auth_headers(register_student(client, email="retake@example.com"))
    for _ in range(3):
        _start(client, h, category="OOP", total=5)
    res = client.post(
        "/api/v1/assessments/attempts", headers=h, json={"category": "OOP", "total_questions": 5}
    )
    assert res.status_code == 429, res.text
    # A different category is unaffected.
    _start(client, h, category="Java", total=5)


def test_total_questions_clamped_to_available_pool(client, monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "sandbox_mode", "disabled")
    h = auth_headers(register_student(client, email="clamp@example.com"))
    # SQL pool without sandbox excludes the sql-type questions; the
    # requested total is clamped to that servable pool (expanded bank:
    # 19 servable SQL questions, so a request for 20 clamps to 19).
    from app.services.seed_data import QUESTIONS

    servable = [q for q in QUESTIONS if q[0] == "SQL" and q[2] not in ("coding", "sql")]
    attempt = _start(client, h, category="SQL", total=20)
    assert attempt["total_questions"] == min(20, len(servable)), attempt
    # Finish is reachable: answer all served questions.
    result = None
    for _ in range(attempt["total_questions"]):
        nxt = client.get(f"/api/v1/assessments/attempts/{attempt['id']}/next", headers=h).json()
        q = nxt["question"]
        assert q is not None
        result = client.post(
            f"/api/v1/assessments/attempts/{attempt['id']}/answers",
            headers=h,
            json={"question_id": q["id"], "answer": q["options"][0] if q.get("options") else "index"},
        ).json()
    assert result["completed"] is True


def _concept_question():
    return AssessmentQuestion(
        category="Python",
        skill_name="Python",
        question_type="concept",
        difficulty=3,
        prompt="Explain the difference between a list and a tuple in Python.",
        options=[],
        correct_answer="immutable",
        explanation="Tuples are immutable and hashable when elements are; lists are mutable.",
        test_cases=[],
    )


def test_concept_scoring_negation_and_stuffing():
    from app.api.v1.skills import _evaluate

    q = _concept_question()
    strong = (
        "Tuples are immutable, so their contents cannot change after creation, "
        "which makes them safe as dictionary keys when elements are hashable. "
        "Lists are mutable sequences that support append and item assignment, "
        "for example when collecting results in a loop."
    )
    _c, strong_score, _f = _evaluate(q, strong)
    assert strong_score >= 0.6, strong_score

    stuffed = "immutable " * 40
    _c, stuffed_score, _f = _evaluate(q, stuffed)
    assert stuffed_score < 0.6, stuffed_score

    negated = (
        "Tuples are not immutable and lists are never mutable in Python; "
        "there is no difference between them at all in practice, because "
        "both behave exactly the same way in every program you write."
    )
    _c, negated_score, _f = _evaluate(q, negated)
    assert negated_score < 0.6, negated_score
    assert negated_score < strong_score


def test_perfect_score_proficiency_not_capped_below_requirement(client):
    """Difficulty-3 perfect answers must reach the max required proficiency (8)."""
    from app.api.v1.skills import _complete_attempt
    from app.models.entities import User
    from app.models.platform import AssessmentAnswer, AssessmentAttempt

    register_student(client, email="perfect@example.com")
    db = SessionLocal()
    user = db.query(User).filter_by(email="perfect@example.com").one()
    attempt = AssessmentAttempt(
        user_id=user.id, category="Python", status="in_progress", total_questions=3
    )
    db.add(attempt)
    db.flush()
    answers = []
    for _ in range(3):
        q = AssessmentQuestion(
            category="Python",
            skill_name="Python",
            question_type="mcq",
            difficulty=3,
            prompt="q",
            options=["a"],
            correct_answer="a",
            explanation="",
            test_cases=[],
        )
        db.add(q)
        db.flush()
        a = AssessmentAnswer(
            attempt_id=attempt.id, question_id=q.id, answer="a", is_correct=True, score=1.0
        )
        db.add(a)
        answers.append(a)
    db.flush()
    _complete_attempt(db, attempt, answers)
    db.commit()
    assert attempt.topic_scores["Python"] >= 8.0, attempt.topic_scores
    db.close()
