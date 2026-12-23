"""Fix Phase 2: list endpoints backing the unblock + admin-announcement UIs."""

from tests.conftest import auth_headers, register_student


def test_blocks_list_only_own_and_unblock(client):
    a = register_student(client, email="a@example.com", name="Student A")
    b = register_student(client, email="b@example.com", name="Student B")
    ha, hb = auth_headers(a), auth_headers(b)
    assert client.get("/api/v1/blocks", headers=ha).json() == []
    assert client.post(f"/api/v1/blocks/{b['user']['id']}", headers=ha).status_code == 200
    rows = client.get("/api/v1/blocks", headers=ha).json()
    assert [r["user_id"] for r in rows] == [b["user"]["id"]]
    assert rows[0]["name"] == "Student B"
    # The blocked student is not told who blocked them.
    assert client.get("/api/v1/blocks", headers=hb).json() == []
    assert client.delete(f"/api/v1/blocks/{b['user']['id']}", headers=ha).status_code == 200
    assert client.get("/api/v1/blocks", headers=ha).json() == []


def test_admin_announcements_list_includes_inactive_and_all_audiences(client, admin_headers):
    s = register_student(client, email="s@example.com", name="Student S")
    hs = auth_headers(s)
    created = client.post(
        "/api/v1/admin/announcements",
        json={"title": "Students only", "body": "For students", "audience": "students"},
        headers=admin_headers,
    )
    assert created.status_code == 201, created.text
    ann_id = created.json()["id"]
    # Public list for the admin (staff audience) hides students-only items...
    assert all(a["id"] != ann_id for a in client.get("/api/v1/announcements", headers=admin_headers).json())
    # ...but the admin management list shows it.
    listing = client.get("/api/v1/admin/announcements", headers=admin_headers).json()
    assert listing["total"] == 1
    assert listing["items"][0]["is_active"] is True
    # Students cannot use the admin list.
    assert client.get("/api/v1/admin/announcements", headers=hs).status_code == 403
    # After deactivation it stays visible to admins as inactive, hidden publicly.
    assert client.delete(f"/api/v1/admin/announcements/{ann_id}", headers=admin_headers).status_code == 200
    listing = client.get("/api/v1/admin/announcements", headers=admin_headers).json()
    assert listing["items"][0]["is_active"] is False
    assert client.get("/api/v1/announcements", headers=hs).json() == []
