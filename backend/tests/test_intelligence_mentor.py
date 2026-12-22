"""Phase 2 career mentor: provenance, personalisation, isolation."""

from tests.conftest import auth_headers, register_student


def test_mentor_plan_and_ask(client):
    body = register_student(client)
    h = auth_headers(body)
    plan = client.get("/api/v1/assistant/mentor", headers=h)
    assert plan.status_code == 200, plan.text
    data = plan.json()
    assert data["engine"] == "local-deterministic-nlp"
    assert data["weekly_plan"] and data["provenance_note"]
    assert "verified_skills" in data["verified_facts"]
    ask = client.post(
        "/api/v1/assistant/mentor/ask",
        json={"question": "Which skills am I missing for my target role?"},
        headers=h,
    )
    assert ask.status_code == 200, ask.text
    assert ask.json()["intent"] == "gap"
    assert "verified" in ask.json()["answer"].lower()


def test_mentor_requires_student_and_isolates(client, admin_headers):
    assert client.get("/api/v1/assistant/mentor").status_code == 401
    assert client.get("/api/v1/assistant/mentor", headers=admin_headers).status_code == 403
    a = auth_headers(register_student(client, email="a@example.com"))
    b = auth_headers(register_student(client, email="b@example.com", name="Bee"))
    ra = client.post(
        "/api/v1/assistant/mentor/ask", json={"question": "What is my weekly plan?"}, headers=a
    ).json()
    rb = client.post(
        "/api/v1/assistant/mentor/ask", json={"question": "What is my weekly plan?"}, headers=b
    ).json()
    assert ra["intent"] == rb["intent"] == "plan"
    assert "b@example.com" not in str(ra) and "a@example.com" not in str(rb)
