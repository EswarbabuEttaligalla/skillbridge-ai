"""Phase 3 QA defect regressions (2026-12-24 website QA report).

Covers: JD dashboards false positive, skill-gap explanations citing
nonexistent assessments, interview repetition + keyword-stuffing
subscores, mentor relevance/citations/no-guarantee disclaimer, roadmap
hours overrun + superseded-task mutation, asset caching headers.
"""

import json
from pathlib import Path

from app.services.intelligence import evaluate_answer_semantic
from app.services.resume import parse_job_description
from tests.conftest import auth_headers, register_student

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_jd_bare_dashboards_is_not_data_analysis():
    job = parse_job_description(
        "Frontend Developer\nRequired: React, CSS. Build dashboards for "
        "internal admin tools and a monitoring dashboard.\n"
    )
    assert "Data Analysis" not in job["required_skills"]
    assert "Data Analysis" not in job["preferred_skills"]
    assert "React" in job["required_skills"]


def test_jd_analytics_dashboards_still_implies_data_analysis():
    job = parse_job_description(
        "Analyst\nRequired: SQL. Build analytics dashboards and reporting dashboards.\n"
    )
    assert "Data Analysis" in job["required_skills"]


def test_skill_gap_never_cites_nonexistent_assessment(client):
    h = auth_headers(register_student(client))
    res = client.get("/api/v1/students/me/skill-gap", params={"role": "Data Analyst"}, headers=h)
    assert res.status_code == 200, res.text
    items = res.json()["items"]
    assert items
    for item in items:
        assert "assessment_available" in item
        if not item["assessment_available"]:
            assert f"take a {item['skill']} assessment" not in item["explanation"]
            assert "no" in item["explanation"].lower()
            assert "assessment is currently available" in item["explanation"]


def test_stuffed_repeated_answer_subscores_not_perfect():
    concepts = ["caching", "database", "authentication", "api"]
    stuffed = (
        "Caching improves performance latency greatly because cache stores frequent data. " * 5
        + "Database stores tables indexes queries records because sql persists structured information. " * 5
        + "Authentication uses jwt token session login because identity verification protects accounts. " * 5
        + "Api endpoint rest http interface because clients communicate through requests responses. " * 5
    )
    result = evaluate_answer_semantic(concepts, stuffed)
    assert result["repetition_detected"] is True
    assert result["technical_correctness"] < 10.0
    assert result["completeness"] < 10.0
    assert result["explanation_quality"] < 10.0
    assert result["overall"] <= 4.0


def test_numbered_filler_salad_is_discounted():
    concepts = ["caching", "database", "authentication", "api"]
    salad = " ".join(
        f"caching database authentication api word{i} concept{i} detail{i} example{i} because reason{i}."
        for i in range(20)
    )
    result = evaluate_answer_semantic(concepts, salad)
    assert result["repetition_detected"] is True
    assert result["technical_correctness"] < 10.0
    assert result["explanation_quality"] < 10.0
    assert result["overall"] <= 4.0


def test_genuine_answer_still_scores_well():
    concepts = ["caching", "database"]
    answer = (
        "Caching stores frequent responses in Redis because repeated database "
        "reads are slow, for example a product page served to thousands of users. "
        "The database remains the source of truth with indexed tables, however "
        "cache invalidation must expire stale entries so users never see old prices."
    )
    result = evaluate_answer_semantic(concepts, answer)
    assert result["repetition_detected"] is False
    assert result["matched_concepts"] == concepts
    assert result["technical_correctness"] == 10.0


def test_interview_questions_rotate_between_sessions(client):
    h = auth_headers(register_student(client))
    sessions = []
    for _ in range(3):
        res = client.post(
            "/api/v1/interviews",
            json={"category": "DSA", "difficulty": "easy"},
            headers=h,
        )
        assert res.status_code == 201, res.text
        sessions.append([q["prompt"] for q in res.json()["questions"]])
    assert sessions[0] != sessions[1]
    assert sessions[1] != sessions[2]
    # Second session must include the question unseen in the first.
    assert set(sessions[1]) - set(sessions[0])


def test_mentor_guarantee_question_and_disclaimer(client):
    h = auth_headers(register_student(client))
    res = client.post(
        "/api/v1/assistant/mentor/ask",
        json={"question": "Will SkillBridge guarantee me a job if I finish the roadmap?"},
        headers=h,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["intent"] == "guarantee"
    assert "cannot guarantee" in body["answer"]
    assert "does not guarantee" in body["disclaimer"]
    assert body["disclaimer"] in body["answer"]
    assert len(body["citations"]) <= 3
    assert all(c["relevance"] >= 0.05 for c in body["citations"])


def test_mentor_intent_word_boundaries_and_skill_focus(client):
    h = auth_headers(register_student(client))
    # "Next" inside Next.js must not trigger the weekly-plan intent.
    res = client.post(
        "/api/v1/assistant/mentor/ask",
        json={"question": "Should I learn Next.js for frontend roles?"},
        headers=h,
    )
    assert res.status_code == 200, res.text
    assert res.json()["intent"] != "plan"
    # Skill-specific question gets a skill-specific answer.
    res = client.post(
        "/api/v1/assistant/mentor/ask",
        json={"question": "How do I improve my Python?"},
        headers=h,
    )
    assert res.status_code == 200, res.text
    assert "Python" in res.json()["answer"]
    assert res.json()["disclaimer"] in res.json()["answer"]


def test_roadmap_hours_within_budget_and_superseded_tasks_locked(client):
    h = auth_headers(register_student(client))
    for weekly in (2, 8):
        res = client.post(
            "/api/v1/roadmaps/generate",
            json={"career_role": "Data Analyst", "weekly_hours": weekly},
            headers=h,
        )
        assert res.status_code == 201, res.text
        body = res.json()
        assert body["weeks"]
        for week in body["weeks"]:
            total = sum(t["estimated_hours"] for t in week["tasks"])
            assert total <= weekly + 1e-9, (weekly, week, total)
            for task in week["tasks"]:
                if "no SkillBridge" in task["title"]:
                    assert task["task_type"] == "review"
        if weekly == 2:
            superseded_task_id = body["weeks"][0]["tasks"][0]["id"]
        else:
            active_task_id = body["weeks"][0]["tasks"][0]["id"]
    # Task on the superseded (2h) roadmap can no longer be mutated.
    res = client.patch(
        f"/api/v1/roadmaps/tasks/{superseded_task_id}",
        json={"status": "completed"},
        headers=h,
    )
    assert res.status_code == 409, res.text
    # Active roadmap task still updates.
    res = client.patch(
        f"/api/v1/roadmaps/tasks/{active_task_id}",
        json={"status": "completed"},
        headers=h,
    )
    assert res.status_code == 200, res.text


def test_asset_caching_headers_configured():
    vercel = json.loads((REPO_ROOT / "frontend" / "vercel.json").read_text())
    by_source = {rule["source"]: rule["headers"] for rule in vercel["headers"]}
    asset_headers = {h["key"]: h["value"] for h in by_source["/assets/(.*)"]}
    assert asset_headers["Cache-Control"] == "public, max-age=31536000, immutable"
    index_headers = {h["key"]: h["value"] for h in by_source["/index.html"]}
    assert index_headers["Cache-Control"] == "no-cache"
    nginx = (REPO_ROOT / "frontend" / "nginx.conf").read_text()
    assert "location /assets/" in nginx
    assert "expires 365d" in nginx
