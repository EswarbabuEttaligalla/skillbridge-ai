from tests.conftest import auth_headers, register_student


def make_institution(client, admin_headers, code="INST-A"):
    res = client.post(
        "/api/v1/institutions",
        headers=admin_headers,
        json={"name": f"Institute {code}", "code": code, "city": "Hyderabad"},
    )
    assert res.status_code == 201, res.text
    return res.json()


def make_staff(client, admin_headers, institution_id, email, role="placement_officer"):
    res = client.post(
        f"/api/v1/institutions/{institution_id}/staff",
        headers=admin_headers,
        json={"email": email, "password": "CedarBridge55!", "full_name": "Staff Member", "role": role},
    )
    assert res.status_code == 201, res.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "CedarBridge55!"})
    assert login.status_code == 200
    # Staff-created accounts must change the temporary password first.
    changed = client.post(
        "/api/v1/auth/change-password",
        headers=auth_headers(login.json()),
        json={"current_password": "CedarBridge55!", "new_password": "WillowStream66!"},
    )
    assert changed.status_code == 200, changed.text
    login = client.post("/api/v1/auth/login", json={"email": email, "password": "WillowStream66!"})
    assert login.status_code == 200
    return auth_headers(login.json())


def test_student_cannot_read_another_student_or_list_students(client):
    alice = register_student(client, email="alice@example.com", name="Alice")
    bob = register_student(client, email="bob@example.com", name="Bob")
    res = client.get(f"/api/v1/students/{bob['user']['id']}/profile", headers=auth_headers(alice))
    assert res.status_code == 404  # existence not confirmed
    assert client.get("/api/v1/students", headers=auth_headers(alice)).status_code == 403
    # Own profile is fine.
    own = client.get(f"/api/v1/students/{alice['user']['id']}/profile", headers=auth_headers(alice))
    assert own.status_code == 200


def test_staff_scoped_to_own_institution(client, admin_headers):
    inst_a = make_institution(client, admin_headers, "INST-A")
    inst_b = make_institution(client, admin_headers, "INST-B")
    student_a = register_student(
        client, email="a@example.com", name="Student A", institution_code=inst_a["join_code"]
    )
    student_b = register_student(
        client, email="b@example.com", name="Student B", institution_code=inst_b["join_code"]
    )
    officer_a = make_staff(client, admin_headers, inst_a["id"], "officer@a.example.com")

    listed = client.get("/api/v1/students", headers=officer_a)
    assert listed.status_code == 200
    emails = {row["email"] for row in listed.json()["items"]}
    assert emails == {"a@example.com"}

    assert (
        client.get(f"/api/v1/students/{student_a['user']['id']}/profile", headers=officer_a).status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/students/{student_b['user']['id']}/profile", headers=officer_a).status_code
        == 404
    )
    # Explicitly asking for the other institution is forbidden.
    assert (
        client.get("/api/v1/students", headers=officer_a, params={"institution_id": inst_b["id"]}).status_code
        == 403
    )


def test_only_platform_admin_creates_institutions(client):
    student = register_student(client)
    res = client.post(
        "/api/v1/institutions", headers=auth_headers(student), json={"name": "Fake Institute", "code": "FAKE"}
    )
    assert res.status_code == 403


def test_college_admin_manages_own_institution_only(client, admin_headers):
    inst_a = make_institution(client, admin_headers, "INST-A")
    inst_b = make_institution(client, admin_headers, "INST-B")
    college_admin = make_staff(
        client, admin_headers, inst_a["id"], "cadmin@a.example.com", role="college_admin"
    )
    ok = client.post(
        f"/api/v1/institutions/{inst_a['id']}/departments",
        headers=college_admin,
        json={"name": "Computer Science", "code": "CSE"},
    )
    assert ok.status_code == 201, ok.text
    denied = client.post(
        f"/api/v1/institutions/{inst_b['id']}/departments",
        headers=college_admin,
        json={"name": "Computer Science", "code": "CSE"},
    )
    assert denied.status_code == 403
    # College admin cannot mint a platform admin through the staff endpoint.
    escalate = client.post(
        f"/api/v1/institutions/{inst_a['id']}/staff",
        headers=college_admin,
        json={
            "email": "evil@example.com",
            "password": "ShadowFox123!",
            "full_name": "Evil",
            "role": "platform_admin",
        },
    )
    assert escalate.status_code == 422


def test_profile_update_validation_and_completeness(client, admin_headers):
    inst = make_institution(client, admin_headers, "INST-A")
    dept = client.post(
        f"/api/v1/institutions/{inst['id']}/departments",
        headers=admin_headers,
        json={"name": "Computer Science", "code": "CSE"},
    ).json()
    student = register_student(client, institution_code=inst["join_code"])
    headers = auth_headers(student)
    res = client.put(
        "/api/v1/students/me/profile",
        headers=headers,
        json={
            "degree": "B.Tech",
            "graduation_year": 2027,
            "target_roles": ["Backend Developer"],
            "weekly_study_hours": 10,
            "department_id": dept["id"],
        },
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["department_name"] == "Computer Science"
    assert body["institution_name"] == "Institute INST-A"
    assert body["profile_completeness"] > 0

    bad_year = client.put("/api/v1/students/me/profile", headers=headers, json={"graduation_year": 1990})
    assert bad_year.status_code == 422
    bad_hours = client.put("/api/v1/students/me/profile", headers=headers, json={"weekly_study_hours": 500})
    assert bad_hours.status_code == 422


def test_export_and_delete_account(client):
    student = register_student(client)
    headers = auth_headers(student)
    exported = client.get("/api/v1/users/me/export", headers=headers)
    assert exported.status_code == 200
    assert exported.json()["account"]["email"] == "student@example.com"

    wrong = client.request("DELETE", "/api/v1/users/me", headers=headers, json={"password": "WrongPass123!"})
    assert wrong.status_code == 400
    deleted = client.request(
        "DELETE", "/api/v1/users/me", headers=headers, json={"password": "RiverStone42!"}
    )
    assert deleted.status_code == 204
    login = client.post(
        "/api/v1/auth/login", json={"email": "student@example.com", "password": "RiverStone42!"}
    )
    assert login.status_code == 401
