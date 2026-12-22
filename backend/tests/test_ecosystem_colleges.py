from tests.conftest import auth_headers, register_student


def _make_college(client, admin_headers, name="Alpha Institute of Technology", code="ALPHA"):
    res = client.post(
        "/api/v1/institutions",
        json={"name": name, "code": code, "city": "Pune", "state": "Maharashtra"},
        headers=admin_headers,
    )
    assert res.status_code == 201, res.text
    return res.json()


def test_college_search_select_pending_verify_flow(client, admin_headers):
    college = _make_college(client, admin_headers)
    # Public search (registration autocomplete), no join code exposed.
    res = client.get("/api/v1/colleges", params={"q": "alpha"})
    assert res.status_code == 200
    assert res.json()[0]["name"] == "Alpha Institute of Technology"
    assert "join_code" not in res.json()[0]

    student = register_student(client, email="s1@example.com")
    h = auth_headers(student)
    res = client.post(f"/api/v1/colleges/{college['id']}/select", headers=h, json={})
    assert res.status_code == 200, res.text
    assert res.json()["affiliation_status"] == "selected"  # never auto-verified

    res = client.post("/api/v1/colleges/me/request-verification", headers=h, json={})
    assert res.json()["affiliation_status"] == "pending"

    # Platform admin approves from the queue.
    queue = client.get(f"/api/v1/colleges/{college['id']}/affiliation-requests", headers=admin_headers)
    assert queue.status_code == 200 and len(queue.json()) == 1
    mid = queue.json()[0]["membership_id"]
    res = client.post(
        f"/api/v1/colleges/{college['id']}/affiliation-requests/{mid}/decide",
        headers=admin_headers,
        json={"approve": True},
    )
    assert res.json()["affiliation_status"] == "verified"
    # Verified affiliation cannot be casually changed.
    other = _make_college(client, admin_headers, "Beta College", "BETA")
    res = client.post(f"/api/v1/colleges/{other['id']}/select", headers=h, json={})
    assert res.status_code == 409


def test_join_code_still_verifies_and_registration_selection(client, admin_headers):
    college = _make_college(client, admin_headers)
    # Registration with directory selection -> selected, not verified.
    res = client.post(
        "/api/v1/auth/register",
        json={
            "email": "s2@example.com",
            "password": "GranitePeak88!",
            "full_name": "Second Student",
            "institution_id": college["id"],
        },
    )
    assert res.status_code == 201, res.text
    h = auth_headers(res.json())
    profile = client.get("/api/v1/students/me/profile", headers=h).json()
    assert profile["affiliation_status"] == "selected"
    # Optional join code upgrades to verified.
    res = client.post("/api/v1/institutions/join", headers=h, json={"join_code": college["join_code"]})
    assert res.status_code == 200, res.text
    assert res.json()["affiliation_status"] == "verified"


def test_missing_college_request_admin_approval(client, admin_headers):
    student = register_student(client, email="s3@example.com")
    h = auth_headers(student)
    res = client.post(
        "/api/v1/college-requests",
        headers=h,
        json={"name": "Gamma University", "city": "Jaipur", "state": "Rajasthan"},
    )
    assert res.status_code == 201, res.text
    rid = res.json()["id"]
    assert client.get("/api/v1/colleges", params={"q": "gamma"}).json() == []
    # Students cannot approve their own request.
    assert (
        client.post(
            f"/api/v1/admin/college-requests/{rid}/decide", headers=h, json={"approve": True}
        ).status_code
        == 403
    )
    res = client.post(
        f"/api/v1/admin/college-requests/{rid}/decide",
        headers=admin_headers,
        json={"approve": True},
    )
    assert res.json()["status"] == "approved"
    found = client.get("/api/v1/colleges", params={"q": "gamma"}).json()
    assert len(found) == 1 and found[0]["city"] == "Jaipur"


def test_discovery_public_profile_privacy(client, admin_headers):
    a = register_student(client, email="disc-a@example.com", name="Asha Rao")
    b = register_student(client, email="disc-b@example.com", name="Bala Kumar")
    ha, hb = auth_headers(a), auth_headers(b)
    # B completes public profile fields.
    res = client.put(
        "/api/v1/students/me/profile",
        headers=hb,
        json={
            "headline": "Aspiring backend developer",
            "learning_interests": ["DSA", "Backend"],
            "availability": "Open to project collaboration",
            "achievements": ["Hackathon finalist"],
            "is_public": True,
        },
    )
    assert res.status_code == 200, res.text
    found = client.get("/api/v1/discover/students", headers=ha, params={"q": "Bala"})
    assert found.status_code == 200, found.text
    items = found.json()["items"]
    assert len(items) == 1
    assert items[0]["headline"] == "Aspiring backend developer"
    assert "email" not in items[0] and "phone" not in items[0]
    # Private profile disappears from discovery and direct view.
    client.put("/api/v1/students/me/profile", headers=hb, json={"is_public": False})
    assert client.get("/api/v1/discover/students", headers=ha, params={"q": "Bala"}).json()["items"] == []
    uid = items[0]["user_id"]
    assert client.get(f"/api/v1/students/{uid}/public-profile", headers=ha).status_code == 404
