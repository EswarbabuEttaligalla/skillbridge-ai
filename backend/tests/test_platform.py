"""End-to-end journey across Phases 2-8 with deterministic local engines."""

import io

from tests.conftest import auth_headers, register_student
from tests.test_rbac_isolation import make_institution, make_staff

RESUME_TEXT = """Priya Sharma
priya@example.com | +91 98765 43210 | https://github.com/priya

Summary
Backend-focused student who builds APIs with Python and FastAPI.

Education
B.Tech Computer Science, Institute of Technology, 2027

Technical Skills
Python, FastAPI, SQL, PostgreSQL, Docker, Git, REST APIs

Projects
- Built a REST API platform with FastAPI and PostgreSQL serving 500 users with JWT authentication
- Developed a task queue system using Redis that reduced processing time by 40%
- Designed a database schema for an e-commerce application with optimised SQL queries

Internships
- Backend intern: implemented REST APIs and wrote unit tests with pytest

Certifications
AWS Cloud Practitioner
"""


def make_pdf(text: str) -> bytes:
    import pymupdf

    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_textbox(pymupdf.Rect(40, 40, 550, 800), text, fontsize=10)
    return doc.tobytes()


def make_docx(text: str) -> bytes:
    import docx

    document = docx.Document()
    for line in text.splitlines():
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def upload(client, headers, data: bytes, filename: str):
    return client.post(
        "/api/v1/resumes", headers=headers, files={"file": (filename, data, "application/octet-stream")}
    )


def test_resume_upload_analysis_and_jd_comparison(client):
    student = register_student(client)
    headers = auth_headers(student)

    bad = upload(client, headers, b"not a pdf", "resume.pdf")
    assert bad.status_code == 422
    bad_ext = upload(client, headers, b"hello", "resume.txt")
    assert bad_ext.status_code == 422

    res = upload(client, headers, make_pdf(RESUME_TEXT), "priya-resume.pdf")
    assert res.status_code == 201, res.text
    resume = res.json()
    assert resume["status"] == "processed"
    assert resume["is_active"] is True
    skills = set(resume["skills_mentioned"])
    assert {"Python", "FastAPI", "SQL", "PostgreSQL", "Docker"} <= skills
    assert resume["analysis"]["quality_score"] >= 60
    assert resume["extraction"]["email"] == "priya@example.com"

    # DOCX also works; ownership enforced.
    docx_res = upload(client, headers, make_docx(RESUME_TEXT), "priya.docx")
    assert docx_res.status_code == 201, docx_res.text
    other = register_student(client, email="other@example.com", name="Other Student")
    stolen = client.get(f"/api/v1/resumes/{resume['id']}", headers=auth_headers(other))
    assert stolen.status_code == 404
    download = client.get(f"/api/v1/resumes/{resume['id']}/download", headers=headers)
    assert download.status_code == 200
    assert download.content.startswith(b"%PDF")

    jd = client.post(
        "/api/v1/job-descriptions",
        headers=headers,
        json={
            "title": "Backend Developer Intern",
            "company": "Acme",
            "raw_text": "Backend Developer Intern. Required: Python, FastAPI, SQL, Redis, "
            "System Design. Preferred: Kubernetes. Bachelor degree required. "
            "You will build REST APIs and work with PostgreSQL databases daily.",
        },
    )
    assert jd.status_code == 201, jd.text
    assert "Redis" in jd.json()["parsed"]["required_skills"]

    comparison = client.post(
        "/api/v1/resume-comparisons",
        headers=headers,
        json={"resume_id": resume["id"], "job_description_id": jd.json()["id"]},
    )
    assert comparison.status_code == 201, comparison.text
    report = comparison.json()["report"]
    assert "Python" in report["matched_required_skills"]
    assert "System Design" in report["missing_required_skills"]
    assert 0 < report["required_skill_coverage_percent"] < 100
    assert "not an employment probability" in report["note"]

    # Resume skills are mentioned evidence, never verified.
    my_skills = client.get("/api/v1/students/me/skills", headers=headers).json()["skills"]
    python_entry = next(s for s in my_skills if s["skill"] == "Python")
    assert python_entry["verified_proficiency"] is None
    assert python_entry["evidence"][0]["type"] == "RESUME_MENTIONED"


def answer_current(client, headers, attempt_id, answer_for):
    nxt = client.get(f"/api/v1/assessments/attempts/{attempt_id}/next", headers=headers).json()
    question = nxt["question"]
    if question is None:
        return None
    answer = answer_for(question)
    res = client.post(
        f"/api/v1/assessments/attempts/{attempt_id}/answers",
        headers=headers,
        json={"question_id": question["id"], "answer": answer},
    )
    assert res.status_code == 200, res.text
    return res.json()


def test_assessment_gap_roadmap_interview_project_assistant_journey(client):
    student = register_student(client)
    headers = auth_headers(student)
    client.put(
        "/api/v1/students/me/profile",
        headers=headers,
        json={"primary_target_role": "Backend Developer", "weekly_study_hours": 10},
    )

    careers = client.get("/api/v1/careers", headers=headers)
    assert careers.status_code == 200
    assert len(careers.json()) == 11

    # Gap before assessment: nothing verified.
    gap = client.get("/api/v1/students/me/skill-gap", headers=headers).json()
    assert gap["verified_skill_count"] == 0
    assert all(i["status"] == "not_verified" for i in gap["items"])

    attempt = client.post(
        "/api/v1/assessments/attempts", headers=headers, json={"category": "Python", "total_questions": 5}
    )
    assert attempt.status_code == 201, attempt.text
    attempt_id = attempt.json()["id"]

    def answer_for(question):
        if question["question_type"] == "mcq":
            return question["options"][0]
        if question["question_type"] == "coding":
            if "even" in question["prompt"]:
                return "def solve(nums):\n    return sum(n for n in nums if n % 2 == 0)"
            return (
                "def solve(s):\n    from collections import Counter\n"
                "    counts = Counter(s)\n"
                "    return next((c for c in s if counts[c] == 1), '')"
            )
        return (
            "Lists are mutable and tuples are immutable; hash map collision handling "
            "uses chaining, and a decorator wraps a function with functools. "
            "This explanation is deliberately detailed with examples and trade-offs."
        )

    result = None
    for _ in range(5):
        result = answer_current(client, headers, attempt_id, answer_for)
        if result is None or result["completed"]:
            break
    assert result["completed"] is True
    assert result["attempt"]["score_percent"] > 0
    assert "Python" in result["attempt"]["topic_scores"]

    gap = client.get("/api/v1/students/me/skill-gap", headers=headers).json()
    python_item = next(i for i in gap["items"] if i["skill"] == "Python")
    assert python_item["verified_proficiency"] is not None
    assert python_item["gap"] == round(
        max(0, python_item["required_proficiency"] - python_item["verified_proficiency"]), 2
    )

    # SQL assessment evaluates real queries in the sandbox.
    sql_attempt = client.post(
        "/api/v1/assessments/attempts", headers=headers, json={"category": "SQL", "total_questions": 5}
    ).json()
    sql_answers = {
        "average salary": "SELECT department, AVG(salary) AS avg_salary FROM employees "
        "GROUP BY department HAVING AVG(salary) > 50000",
        "top 3 customers": "SELECT customer_id, SUM(amount) AS total FROM orders "
        "GROUP BY customer_id ORDER BY total DESC LIMIT 3",
    }
    for _ in range(5):
        nxt = client.get(f"/api/v1/assessments/attempts/{sql_attempt['id']}/next", headers=headers).json()
        if not nxt["question"]:
            break
        q = nxt["question"]
        if q["question_type"] == "sql":
            answer = next(v for k, v in sql_answers.items() if k in q["prompt"])
        elif q["question_type"] == "mcq":
            answer = q["options"][0]
        else:
            answer = (
                "An index is a B-tree structure that speeds lookups; HAVING filters "
                "groups after GROUP BY while WHERE filters rows. Indexes cost write "
                "overhead and storage, so they must be chosen carefully with examples."
            )
        res = client.post(
            f"/api/v1/assessments/attempts/{sql_attempt['id']}/answers",
            headers=headers,
            json={"question_id": q["id"], "answer": answer},
        )
        assert res.status_code == 200, res.text
        if res.json()["completed"]:
            break

    # Roadmap from gaps, sized to weekly hours.
    roadmap = client.post("/api/v1/roadmaps/generate", headers=headers, json={})
    assert roadmap.status_code == 201, roadmap.text
    body = roadmap.json()
    assert body["total_tasks"] >= 8
    for week in body["weeks"]:
        assert sum(t["estimated_hours"] for t in week["tasks"]) <= 11
    first_task = body["weeks"][0]["tasks"][0]
    updated = client.patch(
        f"/api/v1/roadmaps/tasks/{first_task['id']}", headers=headers, json={"status": "completed"}
    )
    assert updated.status_code == 200
    assert updated.json()["completed_tasks"] == 1

    # Interview with rubric evaluation.
    interview = client.post(
        "/api/v1/interviews",
        headers=headers,
        json={"category": "Backend Development", "career_role": "Backend Developer", "difficulty": "medium"},
    )
    assert interview.status_code == 201, interview.text
    interview_body = interview.json()
    for question in interview_body["questions"]:
        res = client.post(
            f"/api/v1/interviews/{interview_body['id']}/answers",
            headers=headers,
            json={
                "question_id": question["id"],
                "answer": "First I use JWT access tokens with rotating refresh "
                "tokens stored hashed, expiry and revocation via cookie. "
                "Then I check indexes, cache, N+1 queries, connection "
                "pool and profile slow queries with examples because "
                "measurement matters more than guessing.",
            },
        )
        assert res.status_code == 200, res.text
    final = res.json()
    assert final["status"] == "completed"
    assert final["overall_score"] > 0

    # Project recommendations address gaps; completing one records evidence.
    recs = client.get("/api/v1/projects/recommendations", headers=headers)
    assert recs.status_code == 200
    projects = recs.json()["projects"]
    assert len(projects) >= 10
    chosen = projects[0]
    saved = client.put(
        f"/api/v1/projects/{chosen['id']}/mine",
        headers=headers,
        json={"status": "in_progress", "progress_percent": 40},
    )
    assert saved.status_code == 200
    done = client.put(
        f"/api/v1/projects/{chosen['id']}/mine",
        headers=headers,
        json={
            "status": "completed",
            "github_url": "https://github.com/priya/project",
            "description": "Built and deployed it.",
        },
    )
    assert done.json()["progress_percent"] == 100

    # Assistant answers from own records with citations, tenant-safe.
    conversation = client.post("/api/v1/assistant/conversations", headers=headers, json={})
    assert conversation.status_code == 201
    chat = client.post(
        f"/api/v1/assistant/conversations/{conversation.json()['id']}/messages",
        headers=headers,
        json={"message": "What should I learn next for backend development?"},
    )
    assert chat.status_code == 200, chat.text
    assert chat.json()["citations"]
    assert chat.json()["grounded"] is True


def test_college_analytics_and_admin(client, admin_headers):
    inst_a = make_institution(client, admin_headers, "INST-A")
    inst_b = make_institution(client, admin_headers, "INST-B")
    student = register_student(
        client, email="a@example.com", name="Student A", institution_code=inst_a["join_code"]
    )
    headers = auth_headers(student)
    client.put(
        "/api/v1/students/me/profile",
        headers=headers,
        json={"primary_target_role": "Backend Developer", "weekly_study_hours": 8},
    )
    register_student(client, email="b@example.com", name="Student B", institution_code=inst_b["join_code"])
    officer_a = make_staff(client, admin_headers, inst_a["id"], "officer@a.example.com")

    overview = client.get("/api/v1/analytics/overview", headers=officer_a)
    assert overview.status_code == 200, overview.text
    data = overview.json()
    assert data["total_students"] == 1  # tenant isolation
    assert data["career_role_distribution"][0]["role"] == "Backend Developer"
    assert data["common_skill_gaps"]

    forbidden = client.get(
        "/api/v1/analytics/overview", headers=officer_a, params={"institution_id": inst_b["id"]}
    )
    assert forbidden.status_code == 403

    csv_res = client.get("/api/v1/analytics/report.csv", headers=officer_a)
    assert csv_res.status_code == 200
    assert "Student A" in csv_res.text and "Student B" not in csv_res.text
    pdf_res = client.get("/api/v1/analytics/report.pdf", headers=officer_a)
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")

    admin = client.get("/api/v1/admin/overview", headers=admin_headers)
    assert admin.status_code == 200
    assert admin.json()["institutions"] == 2
    assert client.get("/api/v1/admin/overview", headers=officer_a).status_code == 403
    audit = client.get("/api/v1/admin/audit-logs", headers=admin_headers)
    assert audit.status_code == 200 and audit.json()["total"] > 0 and len(audit.json()["items"]) > 0
