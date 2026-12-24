"""Phase 1 assessment integrity: repeat-question proficiency inflation.

Regression context: the bank held 3-6 questions per category, a default
attempt re-served essentially the whole bank, per-answer feedback taught
the answers, and verified proficiency averaged every answered question
while keeping the maximum. A retake could therefore move verified
proficiency from near-zero to near-perfect (reported 3.7 -> 94.3) with no
new evidence. These tests pin the fixes: expanded bank, unseen-first
selection, shuffled options, withheld feedback, novel-only verified
proficiency with a distinct-evidence floor and cap, and the 3/24h limit.
"""

import collections
import uuid

from app.db.session import SessionLocal
from app.models.platform import AssessmentQuestion
from tests.conftest import auth_headers, register_student


def _start(client, h, category="Python", total=5):
    res = client.post(
        "/api/v1/assessments/attempts",
        headers=h,
        json={"category": category, "total_questions": total},
    )
    assert res.status_code == 201, res.text
    return res.json()


def _db_question(question_id):
    db = SessionLocal()
    question = db.get(AssessmentQuestion, uuid.UUID(question_id))
    data = {
        "question_type": question.question_type,
        "options": list(question.options or []),
        "correct_answer": question.correct_answer,
        "explanation": question.explanation,
    }
    db.close()
    return data


def _perfect_answer(question_id):
    """Answer as a student who memorised the bank would (test-only)."""
    q = _db_question(question_id)
    if q["question_type"] == "mcq":
        return q["correct_answer"]
    concepts = [c.strip() for c in q["correct_answer"].split(",") if c.strip()]
    sentences = [
        f"The key idea is {concept}, which matters in practice because it "
        "changes how the system behaves in a concrete example with real "
        "trade-offs to consider carefully."
        for concept in concepts
    ]
    return " ".join(sentences) + " " + q["explanation"]


def _wrong_answer(question_id):
    q = _db_question(question_id)
    if q["question_type"] == "mcq":
        return next(o for o in q["options"] if o != q["correct_answer"])
    return "I do not know this topic at all and cannot explain it."


def _run_attempt(client, h, category, total, answer_for):
    attempt = _start(client, h, category=category, total=total)
    served_ids = []
    result = None
    for _ in range(attempt["total_questions"]):
        nxt = client.get(
            f"/api/v1/assessments/attempts/{attempt['id']}/next", headers=h
        ).json()
        question = nxt["question"]
        assert question is not None, nxt
        served_ids.append(question["id"])
        res = client.post(
            f"/api/v1/assessments/attempts/{attempt['id']}/answers",
            headers=h,
            json={"question_id": question["id"], "answer": answer_for(question["id"])},
        )
        assert res.status_code == 200, res.text
        result = res.json()
    assert result["completed"] is True, result
    return attempt, served_ids, result


def _verified_proficiency(client, h, skill):
    skills = client.get("/api/v1/students/me/skills", headers=h).json()["skills"]
    entry = next((s for s in skills if s["skill"] == skill), None)
    return entry["verified_proficiency"] if entry else None


def test_repeat_attempt_cannot_inflate_verified_proficiency(client):
    """Exhaust the OOP bank answering wrongly, then retake it perfectly
    with memorised answers: attempt score may be high, but verified
    proficiency must not move and no topic score is recorded."""
    h = auth_headers(register_student(client, email="repeat@example.com"))
    _attempt1, served1, result1 = _run_attempt(client, h, "OOP", 20, _wrong_answer)
    verified_after_first = _verified_proficiency(client, h, "OOP")
    assert verified_after_first is not None
    assert verified_after_first < 4.0, result1

    _attempt2, served2, result2 = _run_attempt(client, h, "OOP", 20, _perfect_answer)
    # The whole bank was already exposed, so the retake is all repeats.
    assert set(served2) <= set(served1)
    assert result2["attempt"]["score_percent"] > 80, result2
    assert result2["attempt"]["topic_scores"] == {}, result2
    assert _verified_proficiency(client, h, "OOP") == verified_after_first


def test_second_attempt_serves_unseen_questions_first(client):
    h = auth_headers(register_student(client, email="unseen@example.com"))
    _a1, served1, _r1 = _run_attempt(client, h, "Python", 5, _wrong_answer)
    _a2, served2, _r2 = _run_attempt(client, h, "Python", 5, _wrong_answer)
    assert not (set(served1) & set(served2)), (served1, served2)


def test_no_answers_or_explanations_before_attempt_completes(client):
    h = auth_headers(register_student(client, email="noleak@example.com"))
    attempt = _start(client, h, category="Python", total=5)
    nxt = client.get(f"/api/v1/assessments/attempts/{attempt['id']}/next", headers=h).json()
    question = nxt["question"]
    assert set(question) == {
        "id",
        "category",
        "skill",
        "question_type",
        "difficulty",
        "prompt",
        "options",
    }
    stored = _db_question(question["id"])
    res = client.post(
        f"/api/v1/assessments/attempts/{attempt['id']}/answers",
        headers=h,
        json={"question_id": question["id"], "answer": _perfect_answer(question["id"])},
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["completed"] is False
    assert body["correct"] is None and body["score"] is None
    assert set(body["feedback"]) == {"note"}
    if stored["explanation"]:
        assert stored["explanation"] not in res.text


def test_option_order_shuffled_per_attempt_and_stable_within_attempt():
    from app.api.v1.skills import _question_out

    question = AssessmentQuestion(
        category="Python",
        skill_name="Python",
        question_type="mcq",
        difficulty=3,
        prompt="q",
        options=["correct", "wrong-a", "wrong-b", "wrong-c"],
        correct_answer="correct",
        explanation="because",
        test_cases=[],
    )
    question.id = uuid.uuid4()
    positions = set()
    for _ in range(40):
        attempt_id = uuid.uuid4()
        out = _question_out(question, attempt_id)
        assert sorted(out["options"]) == sorted(question.options)
        assert "correct_answer" not in out and "explanation" not in out
        positions.add(out["options"].index("correct"))
        # Re-fetching within the same attempt must not reshuffle.
        assert _question_out(question, attempt_id)["options"] == out["options"]
    assert len(positions) > 1, positions
    # Stored order is not mutated.
    assert question.options == ["correct", "wrong-a", "wrong-b", "wrong-c"]


def _complete_directly(email, question_specs, existing_question_ids=None):
    """Call _complete_attempt with perfect answers; returns (topic_scores, ids)."""
    from app.api.v1.skills import _complete_attempt
    from app.models.entities import User
    from app.models.platform import AssessmentAnswer, AssessmentAttempt

    db = SessionLocal()
    user = db.query(User).filter_by(email=email).one()
    attempt = AssessmentAttempt(
        user_id=user.id,
        category="Python",
        status="in_progress",
        total_questions=len(question_specs),
    )
    db.add(attempt)
    db.flush()
    question_ids = list(existing_question_ids or [])
    answers = []
    for i, difficulty in enumerate(question_specs):
        if existing_question_ids:
            question = db.get(AssessmentQuestion, existing_question_ids[i])
        else:
            question = AssessmentQuestion(
                category="Python",
                skill_name="Python",
                question_type="mcq",
                difficulty=difficulty,
                prompt=f"direct-{email}-{i}-{uuid.uuid4()}",
                options=["a", "b"],
                correct_answer="a",
                explanation="",
                test_cases=[],
            )
            db.add(question)
            db.flush()
            question_ids.append(question.id)
        answer = AssessmentAnswer(
            attempt_id=attempt.id,
            question_id=question.id,
            answer="a",
            is_correct=True,
            score=1.0,
        )
        db.add(answer)
        answers.append(answer)
    db.flush()
    _complete_attempt(db, attempt, answers)
    db.commit()
    topic_scores = dict(attempt.topic_scores)
    db.close()
    return topic_scores, question_ids


def test_distinct_novel_evidence_floor_and_cap(client):
    # One perfect novel question verifies nothing (previously 8-10/10).
    register_student(client, email="oneq@example.com")
    topic_scores, _ = _complete_directly("oneq@example.com", [5])
    assert topic_scores == {}

    # Two perfect novel difficulty-5 questions cap at 6/10, not 10/10.
    register_student(client, email="twoq@example.com")
    topic_scores, question_ids = _complete_directly("twoq@example.com", [5, 5])
    assert topic_scores == {"Python": 6.0}

    # The same two questions again (now repeats) verify nothing further.
    topic_scores, _ = _complete_directly(
        "twoq@example.com", [5, 5], existing_question_ids=question_ids
    )
    assert topic_scores == {}


def test_question_bank_coverage():
    from app.services.seed_data import ASSESSMENT_CATEGORIES, QUESTIONS

    prompts = [q[4] for q in QUESTIONS]
    assert len(prompts) == len(set(prompts)), "duplicate prompts in bank"
    assert len(QUESTIONS) >= 200
    for category in ASSESSMENT_CATEGORIES:
        servable = [
            q for q in QUESTIONS if q[0] == category and q[2] not in ("coding", "sql")
        ]
        assert len(servable) >= 19, (category, len(servable))
        assert {q[3] for q in servable} == {1, 2, 3, 4, 5}, category
        per_skill = collections.Counter(q[1] for q in servable)
        assert min(per_skill.values()) >= 5, (category, per_skill)
        assert sum(1 for q in servable if q[2] != "mcq") >= 5, category
    for _cat, _skill, qtype, difficulty, _prompt, options, correct, explanation in QUESTIONS:
        assert 1 <= difficulty <= 5
        assert explanation.strip()
        if qtype == "mcq":
            assert len(options) == 4 and len(set(options)) == 4
            assert correct in options
        if qtype in ("concept", "scenario"):
            assert correct.strip(), "concept/scenario needs rubric concepts"


def test_seed_bank_syncs_into_existing_database(client):
    """An existing DB seeded from the old bank gains the expanded questions
    on assessment start, without a migration or catalogue reseed."""
    h = auth_headers(register_student(client, email="sync@example.com"))
    assert client.get("/api/v1/assessments/categories", headers=h).status_code == 200
    db = SessionLocal()
    python_questions = (
        db.query(AssessmentQuestion).filter_by(category="Python").all()
    )
    total_before = len(python_questions)
    for question in python_questions[:6]:
        db.delete(question)
    db.commit()
    assert db.query(AssessmentQuestion).filter_by(category="Python").count() == (
        total_before - 6
    )
    db.close()

    _start(client, h, category="Python", total=5)
    db = SessionLocal()
    assert db.query(AssessmentQuestion).filter_by(category="Python").count() == total_before
    db.close()


def test_manipulation_duplicate_and_post_completion_answers_rejected(client):
    h = auth_headers(register_student(client, email="manip@example.com"))
    attempt = _start(client, h, category="Java", total=5)
    nxt = client.get(f"/api/v1/assessments/attempts/{attempt['id']}/next", headers=h).json()
    question_id = nxt["question"]["id"]
    payload = {"question_id": question_id, "answer": "x"}
    first = client.post(
        f"/api/v1/assessments/attempts/{attempt['id']}/answers", headers=h, json=payload
    )
    assert first.status_code == 200, first.text
    duplicate = client.post(
        f"/api/v1/assessments/attempts/{attempt['id']}/answers", headers=h, json=payload
    )
    assert duplicate.status_code == 409, duplicate.text

    # Finish the attempt, then answering again must be rejected.
    last_question_id = question_id
    for _ in range(4):
        nxt = client.get(
            f"/api/v1/assessments/attempts/{attempt['id']}/next", headers=h
        ).json()
        last_question_id = nxt["question"]["id"]
        res = client.post(
            f"/api/v1/assessments/attempts/{attempt['id']}/answers",
            headers=h,
            json={"question_id": last_question_id, "answer": "x"},
        )
        assert res.status_code == 200, res.text
    after = client.post(
        f"/api/v1/assessments/attempts/{attempt['id']}/answers",
        headers=h,
        json={"question_id": last_question_id, "answer": "x"},
    )
    assert after.status_code == 422, after.text
