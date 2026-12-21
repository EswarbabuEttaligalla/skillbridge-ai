"""SANDBOX_MODE=disabled: no code execution, coding/SQL excluded, rest works."""

from tests.conftest import auth_headers, register_student


def _disable(monkeypatch):
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "sandbox_mode", "disabled")


def test_sandbox_enabled_flag(monkeypatch):
    from app.services.sandbox import sandbox_enabled

    assert sandbox_enabled() is True
    _disable(monkeypatch)
    assert sandbox_enabled() is False


def test_assessment_pool_excludes_coding_and_sql_when_disabled(client, monkeypatch):
    _disable(monkeypatch)
    tokens = register_student(client)
    headers = auth_headers(tokens)
    start = client.post(
        "/api/v1/assessments/attempts",
        json={"category": "Python", "total_questions": 5},
        headers=headers,
    )
    assert start.status_code in (200, 201), start.text
    attempt_id = start.json()["id"]
    seen_types = set()
    for _ in range(5):
        nxt = client.get(f"/api/v1/assessments/attempts/{attempt_id}/next", headers=headers).json()
        question = nxt["question"]
        if question is None:
            break
        seen_types.add(question["question_type"])
        client.post(
            f"/api/v1/assessments/attempts/{attempt_id}/answers",
            json={"question_id": question["id"], "answer": "print"},
            headers=headers,
        )
    assert seen_types
    assert "coding" not in seen_types
    assert "sql" not in seen_types


def test_interview_excludes_coding_questions_when_disabled(client, monkeypatch):
    _disable(monkeypatch)
    tokens = register_student(client)
    headers = auth_headers(tokens)
    created = client.post(
        "/api/v1/interviews",
        json={"category": "DSA", "difficulty": "hard"},
        headers=headers,
    )
    assert created.status_code in (200, 201), created.text
    types = [q["question_type"] for q in created.json()["questions"]]
    assert types
    assert "coding" not in types


def _question(question_type):
    from app.models.platform import AssessmentQuestion

    return AssessmentQuestion(
        category="Python",
        skill_name="Python",
        question_type=question_type,
        difficulty=1,
        prompt="Write code",
        options=["a", "b"],
        correct_answer="a",
        explanation="Because a",
        test_cases=[{"input": "", "expected": "a"}],
    )


def test_coding_and_sql_evaluation_returns_unavailable_without_executing(monkeypatch):
    import app.api.v1.skills as skills
    from app.services.sandbox import SANDBOX_DISABLED_MESSAGE

    _disable(monkeypatch)

    def _must_not_run(*args, **kwargs):
        raise AssertionError("untrusted code must not execute when sandbox is disabled")

    monkeypatch.setattr(skills, "evaluate_python", _must_not_run)
    monkeypatch.setattr(skills, "evaluate_sql", _must_not_run)
    for qtype in ("coding", "sql"):
        correct, score, detail = skills._evaluate(_question(qtype), "import os; os.system('id')")
        assert correct is False
        assert score == 0.0
        assert detail["sandbox_disabled"] is True
        assert detail["explanation"] == SANDBOX_DISABLED_MESSAGE


def test_mcq_still_works_when_sandbox_disabled(monkeypatch):
    import app.api.v1.skills as skills

    _disable(monkeypatch)
    correct, score, detail = skills._evaluate(_question("mcq"), "a")
    assert correct is True
    assert score == 1.0
    assert "sandbox_disabled" not in detail


def test_coding_interview_returns_unavailable_without_executing(monkeypatch):
    import app.api.v1.learning as learning
    from app.models.platform import InterviewQuestion
    from app.services.sandbox import SANDBOX_DISABLED_MESSAGE

    _disable(monkeypatch)
    monkeypatch.setattr(
        learning,
        "evaluate_python",
        lambda *a, **k: (_ for _ in ()).throw(
            AssertionError("untrusted code must not execute when sandbox is disabled")
        ),
    )
    question = InterviewQuestion(
        position=1, prompt="Implement f()", question_type="coding", rubric={"concepts": []}
    )
    score, detail = learning._evaluate_interview_answer(question, "import os")
    assert score == 0.0
    assert detail["sandbox_disabled"] is True
    assert detail["feedback"] == SANDBOX_DISABLED_MESSAGE


def test_concept_interview_still_works_when_sandbox_disabled(monkeypatch):
    import app.api.v1.learning as learning
    from app.models.platform import InterviewQuestion

    _disable(monkeypatch)
    question = InterviewQuestion(
        position=1,
        prompt="Explain hashing",
        question_type="concept",
        rubric={"concepts": ["hash", "collision"]},
    )
    score, detail = learning._evaluate_interview_answer(
        question,
        "First a hash maps keys to buckets, then collisions are handled because "
        "multiple keys can share a bucket, for example with chaining.",
    )
    assert score > 0
    assert "sandbox_disabled" not in detail
