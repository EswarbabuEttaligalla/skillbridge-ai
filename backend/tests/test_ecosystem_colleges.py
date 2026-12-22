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


def test_connections_follow_block_report_notifications(client):
    a = register_student(client, email="conn-a@example.com", name="Conn A")
    b = register_student(client, email="conn-b@example.com", name="Conn B")
    ha, hb = auth_headers(a), auth_headers(b)
    bid = client.get("/api/v1/discover/students", headers=ha, params={"q": "Conn B"}).json()["items"][0][
        "user_id"
    ]
    res = client.post(f"/api/v1/connections/{bid}", headers=ha, json={})
    assert res.status_code == 201, res.text
    cid = res.json()["id"]
    # B notified, accepts.
    notes = client.get("/api/v1/notifications", headers=hb).json()
    assert notes["unread"] >= 1
    assert (
        client.post(f"/api/v1/connections/{cid}/respond", headers=hb, json={"approve": True}).json()["status"]
        == "accepted"
    )
    assert len(client.get("/api/v1/connections", headers=ha).json()) == 1
    # Follow + report.
    assert client.post(f"/api/v1/follows/{bid}", headers=ha, json={}).json()["following"]
    assert client.delete(f"/api/v1/follows/{bid}", headers=ha).json()["following"] is False
    assert (
        client.post(
            "/api/v1/reports",
            headers=ha,
            json={"target_type": "user", "target_id": bid, "reason": "Spam messages"},
        ).status_code
        == 201
    )
    # Block removes connection and hides profile.
    client.post(f"/api/v1/blocks/{bid}", headers=ha, json={})
    assert client.get("/api/v1/connections", headers=ha).json() == []
    assert client.get(f"/api/v1/students/{bid}/public-profile", headers=ha).status_code == 404
    client.delete(f"/api/v1/blocks/{bid}", headers=ha)
    assert client.get(f"/api/v1/students/{bid}/public-profile", headers=ha).status_code == 200


def test_collab_project_marketplace_flow(client):
    a = register_student(client, email="proj-a@example.com", name="Proj A")
    b = register_student(client, email="proj-b@example.com", name="Proj B")
    ha, hb = auth_headers(a), auth_headers(b)
    res = client.post(
        "/api/v1/collab-projects",
        headers=ha,
        json={
            "title": "AI career assistant",
            "description": "Build an AI-powered career assistant for students across colleges.",
            "technologies": ["React", "Python"],
            "required_skills": ["Python"],
            "roles_needed": ["React developer", "ML engineer"],
            "positions": 2,
            "difficulty": "intermediate",
            "duration_weeks": 6,
        },
    )
    assert res.status_code == 201, res.text
    pid = res.json()["id"]
    assert client.get("/api/v1/collab-projects", headers=hb, params={"technology": "react"}).json()
    app = client.post(
        f"/api/v1/collab-projects/{pid}/apply",
        headers=hb,
        json={"role": "React developer", "message": "I build React apps."},
    )
    assert app.status_code == 201, app.text
    apps = client.get(f"/api/v1/collab-projects/{pid}/applications", headers=ha).json()
    assert len(apps) == 1
    res = client.post(
        f"/api/v1/collab-projects/{pid}/applications/{apps[0]['id']}/respond",
        headers=ha,
        json={"approve": True},
    )
    assert res.json()["status"] == "accepted"
    detail = client.get(f"/api/v1/collab-projects/{pid}", headers=hb).json()
    assert detail["is_member"] and detail["member_count"] == 2
    task = client.post(
        f"/api/v1/collab-projects/{pid}/tasks", headers=hb, json={"title": "Build landing page"}
    )
    assert task.status_code == 201
    assert (
        client.patch(
            f"/api/v1/collab-projects/{pid}/tasks/{task.json()['id']}", headers=hb, json={"status": "done"}
        ).json()["status"]
        == "done"
    )
    assert (
        client.post(
            f"/api/v1/collab-projects/{pid}/updates", headers=hb, json={"body": "Landing page shipped."}
        ).status_code
        == 201
    )
    done = client.patch(f"/api/v1/collab-projects/{pid}", headers=ha, json={"status": "completed"})
    assert done.json()["status"] == "completed"


def test_communities_posts_comments_votes(client):
    a = register_student(client, email="comm-a@example.com", name="Comm A")
    b = register_student(client, email="comm-b@example.com", name="Comm B")
    ha, hb = auth_headers(a), auth_headers(b)
    communities = client.get("/api/v1/communities", headers=ha).json()
    assert any(c["slug"] == "dsa" and c["is_official"] for c in communities)
    dsa = next(c for c in communities if c["slug"] == "dsa")
    # Must join before posting.
    assert (
        client.post(
            f"/api/v1/communities/{dsa['id']}/posts",
            headers=ha,
            json={
                "kind": "question",
                "title": "How to learn DP?",
                "body": "Where do I start with dynamic programming?",
                "tags": ["dp"],
            },
        ).status_code
        == 403
    )
    client.post(f"/api/v1/communities/{dsa['id']}/join", headers=ha, json={})
    client.post(f"/api/v1/communities/{dsa['id']}/join", headers=hb, json={})
    post = client.post(
        f"/api/v1/communities/{dsa['id']}/posts",
        headers=ha,
        json={
            "kind": "question",
            "title": "How to learn DP?",
            "body": "Where do I start with dynamic programming?",
            "tags": ["dp"],
        },
    )
    assert post.status_code == 201, post.text
    pid = post.json()["id"]
    assert (
        client.post(
            f"/api/v1/posts/{pid}/comments",
            headers=hb,
            json={"body": "Start with 1D DP patterns.", "is_answer": True},
        ).status_code
        == 201
    )
    assert client.post(f"/api/v1/posts/{pid}/upvote", headers=hb, json={}).json()["has_upvoted"]
    assert client.post(f"/api/v1/posts/{pid}/bookmark", headers=hb, json={}).json()["is_bookmarked"]
    detail = client.get(f"/api/v1/posts/{pid}", headers=ha).json()
    assert detail["upvotes"] == 1 and detail["comment_count"] == 1
    assert len(client.get("/api/v1/bookmarks", headers=hb).json()) == 1
    trending = client.get(
        f"/api/v1/communities/{dsa['id']}/posts", headers=ha, params={"sort": "trending", "tag": "dp"}
    ).json()
    assert trending and trending[0]["id"] == pid


def test_study_groups_and_peer_partners(client):
    a = register_student(client, email="study-a@example.com", name="Study A")
    b = register_student(client, email="study-b@example.com", name="Study B")
    ha, hb = auth_headers(a), auth_headers(b)
    client.put(
        "/api/v1/students/me/profile",
        headers=hb,
        json={"learning_interests": ["DSA"], "availability": "DSA practice partner"},
    )
    partners = client.get("/api/v1/peer-partners", headers=ha, params={"topic": "DSA"}).json()
    assert any(p["name"] == "Study B" for p in partners)
    g = client.post(
        "/api/v1/study-groups",
        headers=ha,
        json={
            "name": "DSA Daily Grind",
            "topic": "DSA",
            "goal": "150 problems by placements",
            "weekly_target": "25 problems/week",
            "resources": ["https://example.com/sheet"],
        },
    )
    assert g.status_code == 201, g.text
    gid = g.json()["id"]
    assert client.post(f"/api/v1/study-groups/{gid}/join", headers=hb, json={}).json()["is_member"]
    assert (
        client.post(
            f"/api/v1/study-groups/{gid}/checkins",
            headers=hb,
            json={"note": "Solved 5 DP problems", "minutes": 90},
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/study-groups/{gid}/sessions",
            headers=ha,
            json={
                "kind": "mock_interview",
                "title": "Sunday mock interviews",
                "scheduled_at": "2027-01-03T10:00:00Z",
            },
        ).status_code
        == 201
    )
    detail = client.get(f"/api/v1/study-groups/{gid}", headers=hb).json()
    assert detail["total_minutes"] == 90 and len(detail["sessions"]) == 1


def test_events_community_vs_official_registration(client, admin_headers):
    a = register_student(client, email="event-a@example.com", name="Event A")
    b = register_student(client, email="event-b@example.com", name="Event B")
    ha, hb = auth_headers(a), auth_headers(b)
    payload = {
        "title": "Inter-college hackathon",
        "category": "hackathon",
        "mode": "hybrid",
        "location": "Pune",
        "starts_at": "2027-02-01T09:00:00Z",
        "registration_deadline": "2027-01-25T23:59:00Z",
        "description": "A 24-hour hackathon for students from all colleges. Teams of four.",
    }
    res = client.post("/api/v1/events", headers=ha, json=payload)
    assert res.status_code == 201, res.text
    event = res.json()
    assert event["verification_status"] == "community"  # student-submitted, labelled
    assert (
        client.post(f"/api/v1/events/{event['id']}/register", headers=hb, json={}).json()["status"]
        == "registered"
    )
    assert client.post(f"/api/v1/events/{event['id']}/save", headers=hb, json={}).json()["is_saved"]
    listed = client.get("/api/v1/events", headers=hb, params={"category": "hackathon"}).json()
    assert listed and listed[0]["my_registration"] == "registered"
    verified = client.post(f"/api/v1/events/{event['id']}/verify", headers=admin_headers, json={})
    assert verified.json()["verification_status"] == "official"


def test_direct_messaging_requires_connection(client):
    a = register_student(client, email="msg-a@example.com", name="Msg A")
    b = register_student(client, email="msg-b@example.com", name="Msg B")
    ha, hb = auth_headers(a), auth_headers(b)
    bid = client.get("/api/v1/discover/students", headers=ha, params={"q": "Msg B"}).json()["items"][0][
        "user_id"
    ]
    # Not connected yet: messaging forbidden (spam protection).
    assert client.post(f"/api/v1/messages/{bid}", headers=ha, json={"body": "Hi"}).status_code == 403
    cid = client.post(f"/api/v1/connections/{bid}", headers=ha, json={}).json()["id"]
    client.post(f"/api/v1/connections/{cid}/respond", headers=hb, json={"approve": True})
    assert (
        client.post(
            f"/api/v1/messages/{bid}", headers=ha, json={"body": "Hi! Want to build a project together?"}
        ).status_code
        == 201
    )
    convs = client.get("/api/v1/messages/conversations", headers=hb).json()
    assert convs["unread"] == 1
    history = client.get(f"/api/v1/messages/{convs['items'][0]['student']['user_id']}", headers=hb).json()
    assert len(history["messages"]) == 1
    # Reading clears unread.
    assert client.get("/api/v1/messages/conversations", headers=hb).json()["unread"] == 0


def test_accountability_goals_activity_dashboard(client):
    a = register_student(client, email="acc-a@example.com", name="Acc A")
    ha = auth_headers(a)
    goal = client.post(
        "/api/v1/accountability/goals",
        headers=ha,
        json={"title": "Solve 25 DSA problems", "category": "dsa", "target_count": 25, "is_shared": True},
    )
    assert goal.status_code == 201, goal.text
    gid = goal.json()["id"]
    assert (
        client.post(
            f"/api/v1/accountability/goals/{gid}/progress", headers=ha, json={"increment": 10}
        ).json()["progress_count"]
        == 10
    )
    assert (
        client.post(
            "/api/v1/accountability/activity",
            headers=ha,
            json={"kind": "dsa", "note": "10 problems", "minutes": 120},
        ).status_code
        == 201
    )
    summary = client.get("/api/v1/accountability/summary", headers=ha).json()
    assert summary["streak_days"] == 1
    assert summary["minutes_last_7_days"] == 120
    assert summary["dsa_sessions_last_7_days"] == 1
    dash = client.get("/api/v1/ecosystem/dashboard", headers=ha)
    assert dash.status_code == 200, dash.text
    body = dash.json()
    assert body["weekly_goals"] and body["communities"]
    assert "unread_messages" in body and "recommended_projects" in body
