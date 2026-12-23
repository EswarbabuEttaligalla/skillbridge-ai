"""Final-launch regressions: resume negation edges + roadmap task logic."""
from app.services.resume import find_non_evidenced_skills, find_skills
from tests.conftest import register_student


def _skills(text):
    return {s["skill"] for s in find_skills(text)}


def test_negation_edges_not_evidenced():
    for text, skill in [
        ("No hands-on experience with Docker.", "Docker"),
        ("No practical experience in Python.", "Python"),
        ("Only theoretical knowledge of SQL.", "SQL"),
        ("Kubernetes (beginner)", "Kubernetes"),
        ("Java - basics only", "Java"),
        ("Never worked with React.", "React"),
    ]:
        assert skill not in _skills(text), text
        assert skill in {s["skill"] for s in find_non_evidenced_skills(text)}, text


def test_positive_mentions_still_evidenced():
    assert "Python" in _skills("Built Python APIs with FastAPI for two years.")
    assert "Docker" in _skills("Deployed services using Docker in production.")


def _headers(client, email):
    data = register_student(client, email=email)
    return {"Authorization": f"Bearer {data['access_token']}"}


def test_roadmap_task_progress_owner_only_and_reversible(client):
    headers = _headers(client, "roadmap-owner@example.com")
    other = _headers(client, "roadmap-other@example.com")
    roadmap = client.post("/api/v1/roadmaps/generate", headers=headers, json={})
    assert roadmap.status_code == 201, roadmap.text
    body = roadmap.json()
    assert body["progress_percent"] == 0 and body["total_tasks"] > 0
    task = body["weeks"][0]["tasks"][0]

    # Another student cannot touch the task (404, no existence leak).
    denied = client.patch(
        f"/api/v1/roadmaps/tasks/{task['id']}", headers=other, json={"status": "completed"}
    )
    assert denied.status_code == 404

    done = client.patch(
        f"/api/v1/roadmaps/tasks/{task['id']}", headers=headers, json={"status": "completed"}
    )
    assert done.status_code == 200, done.text
    assert done.json()["completed_tasks"] == 1
    assert done.json()["progress_percent"] == round(100 / body["total_tasks"])

    # Idempotent re-complete does not double-count.
    again = client.patch(
        f"/api/v1/roadmaps/tasks/{task['id']}", headers=headers, json={"status": "completed"}
    )
    assert again.json()["completed_tasks"] == 1

    # Un-completing returns progress to zero; invalid status rejected.
    undone = client.patch(
        f"/api/v1/roadmaps/tasks/{task['id']}", headers=headers, json={"status": "pending"}
    )
    assert undone.json()["completed_tasks"] == 0
    assert undone.json()["progress_percent"] == 0
    bad = client.patch(
        f"/api/v1/roadmaps/tasks/{task['id']}", headers=headers, json={"status": "done"}
    )
    assert bad.status_code == 422
