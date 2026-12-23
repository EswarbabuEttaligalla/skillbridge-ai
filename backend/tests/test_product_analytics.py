from conftest import register_student


def test_product_analytics_admin_only_aggregate(client, admin_headers):
    student = register_student(client, email="funnel@example.com")
    headers = {"Authorization": f"Bearer {student['access_token']}"}
    assert client.get("/api/v1/admin/product-analytics", headers=headers).status_code == 403
    assert client.get("/api/v1/admin/product-analytics").status_code == 401
    res = client.get("/api/v1/admin/product-analytics", headers=admin_headers)
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["students_registered"] == 1
    stages = {f["stage"]: f for f in data["funnel"]}
    assert stages["registered"]["students"] == 1
    assert stages["registered"]["percent_of_registered"] == 100.0
    assert stages["assessment_completed"]["students"] == 0
    # Aggregate only: no personal identifiers anywhere in payload.
    text = res.text.lower()
    assert "funnel@example.com" not in text and "test student" not in text
    assert "aggregate counts only" in data["privacy_note"].lower()
