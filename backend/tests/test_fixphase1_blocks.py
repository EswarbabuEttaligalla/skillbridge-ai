"""Fix Phase 1 item 10: block filters, institution scoping, event dates."""

from tests.conftest import auth_headers, register_student
from tests.test_rbac_isolation import make_institution

EVENT = {
    "title": "Block filter hackathon",
    "description": "An event used to verify block filtering and date rules.",
    "category": "hackathon",
    "starts_at": "2027-02-01T09:00:00Z",
    "ends_at": "2027-02-01T17:00:00Z",
}


def _pair(client, a="block-a@example.com", b="block-b@example.com"):
    body_a = register_student(client, email=a, name="Student A")
    body_b = register_student(client, email=b, name="Student B")
    return body_a, auth_headers(body_a), body_b, auth_headers(body_b)


def test_bookmarks_hidden_after_block(client):
    body_a, ha, _body_b, hb = _pair(client)
    community = client.post("/api/v1/communities", headers=ha, json={"name": "Block Test Community"}).json()
    post = client.post(
        f"/api/v1/communities/{community['id']}/posts",
        headers=ha,
        json={"title": "A useful post", "body": "Body of the useful post here."},
    ).json()
    assert client.post(f"/api/v1/posts/{post['id']}/bookmark", headers=hb).status_code == 200
    assert len(client.get("/api/v1/bookmarks", headers=hb).json()) == 1
    assert client.post(f"/api/v1/blocks/{body_a['user']['id']}", headers=hb).status_code == 200
    assert client.get("/api/v1/bookmarks", headers=hb).json() == []


def test_event_register_save_and_intelligence_respect_blocks(client):
    body_a, ha, _body_b, hb = _pair(client, "ev-a@example.com", "ev-b@example.com")
    event = client.post("/api/v1/events", headers=ha, json=EVENT).json()
    assert client.post(f"/api/v1/blocks/{body_a['user']['id']}", headers=hb).status_code == 200
    assert client.post(f"/api/v1/events/{event['id']}/register", headers=hb).status_code == 404
    assert client.post(f"/api/v1/events/{event['id']}/save", headers=hb).status_code == 404
    intel = client.get("/api/v1/community-intelligence", headers=hb).json()
    assert all(e["id"] != event["id"] for e in intel["upcoming_events"])


def test_community_and_event_institution_scoping(client, admin_headers):
    inst_a = make_institution(client, admin_headers, "SCOPE-A")
    inst_b = make_institution(client, admin_headers, "SCOPE-B")
    body = register_student(
        client, email="scoped@example.com", name="Scoped", institution_code=inst_a["join_code"]
    )
    h = auth_headers(body)
    # Own verified institution: allowed. Other institution: rejected.
    ok = client.post(
        "/api/v1/communities",
        headers=h,
        json={"name": "Scoped Community", "institution_id": inst_a["id"]},
    )
    assert ok.status_code == 201, ok.text
    denied = client.post(
        "/api/v1/communities",
        headers=h,
        json={"name": "Other Community", "institution_id": inst_b["id"]},
    )
    assert denied.status_code == 422, denied.text
    ok_event = client.post("/api/v1/events", headers=h, json={**EVENT, "institution_id": inst_a["id"]})
    assert ok_event.status_code == 201, ok_event.text
    denied_event = client.post("/api/v1/events", headers=h, json={**EVENT, "institution_id": inst_b["id"]})
    assert denied_event.status_code == 422, denied_event.text
    # Null institution stays allowed.
    assert client.post("/api/v1/communities", headers=h, json={"name": "Open Community"}).status_code == 201

    # A merely selected (unverified) affiliation does not count.
    unverified = register_student(client, email="unverified@example.com", name="Unverified")
    hu = auth_headers(unverified)
    assert client.post(f"/api/v1/colleges/{inst_a['id']}/select", headers=hu, json={}).status_code == 200
    denied2 = client.post(
        "/api/v1/communities",
        headers=hu,
        json={"name": "Unverified Community", "institution_id": inst_a["id"]},
    )
    assert denied2.status_code == 422, denied2.text


def test_event_date_validation(client):
    _a, ha, _b, _hb = _pair(client, "date-a@example.com", "date-b@example.com")
    bad_end = {**EVENT, "ends_at": "2027-02-01T08:00:00Z"}
    assert client.post("/api/v1/events", headers=ha, json=bad_end).status_code == 422
    bad_deadline = {**EVENT, "registration_deadline": "2027-02-02T09:00:00Z"}
    assert client.post("/api/v1/events", headers=ha, json=bad_deadline).status_code == 422
    past = {**EVENT, "starts_at": "2020-01-01T09:00:00Z", "ends_at": "2020-01-01T17:00:00Z"}
    assert client.post("/api/v1/events", headers=ha, json=past).status_code == 422
    assert client.post("/api/v1/events", headers=ha, json=EVENT).status_code == 201


def test_whitespace_only_message_rejected(client):
    body_a, ha, body_b, hb = _pair(client, "msg-a@example.com", "msg-b@example.com")
    conn = client.post(f"/api/v1/connections/{body_b['user']['id']}", headers=ha).json()
    assert (
        client.post(
            f"/api/v1/connections/{conn['id']}/respond", headers=hb, json={"approve": True}
        ).status_code
        == 200
    )
    res = client.post(f"/api/v1/messages/{body_b['user']['id']}", headers=ha, json={"body": "   \n\t  "})
    assert res.status_code == 422, res.text
    ok = client.post(f"/api/v1/messages/{body_b['user']['id']}", headers=ha, json={"body": "  hello  "})
    assert ok.status_code == 201 and ok.json()["body"] == "hello"
    _ = body_a
