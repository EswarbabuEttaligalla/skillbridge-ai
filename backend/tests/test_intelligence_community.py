"""Phase 6 community intelligence evaluation."""

from app.services.intelligence import suggest_tags
from tests.conftest import auth_headers, register_student


def test_suggest_tags_and_duplicates(client):
    assert "REST APIs" in suggest_tags("How do api endpoints work?", "backend services")
    h = auth_headers(register_student(client))
    comms = client.get("/api/v1/communities", headers=h).json()
    cid = comms[0]["id"]
    client.post(f"/api/v1/communities/{cid}/join", json={}, headers=h)
    post = client.post(
        f"/api/v1/communities/{cid}/posts",
        json={
            "kind": "question",
            "title": "How to optimise SQL database queries?",
            "body": "My relational database queries are slow",
            "tags": ["SQL"],
        },
        headers=h,
    )
    assert post.status_code in (200, 201), post.text
    dup = client.post(
        "/api/v1/communities/suggest-tags",
        json={"title": "How to optimise SQL database queries?", "body": "relational database queries slow"},
        headers=h,
    )
    assert dup.status_code == 200, dup.text
    assert dup.json()["possible_duplicates"], "near-identical question must be flagged"
    intel = client.get("/api/v1/community-intelligence", headers=h)
    assert intel.status_code == 200, intel.text
    note = intel.json()["placement_preparation_indicator"]["note"]
    assert "not a job-selection probability" in note
