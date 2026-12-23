"""Fix Phase 1 item 6: CSV formula-injection escaping on every cell."""

import csv
import io
import uuid

from app.api.v1.analytics import csv_safe_cell
from app.db.session import SessionLocal
from app.models.entities import Department, InstitutionMembership, StudentProfile, User
from tests.conftest import register_student
from tests.test_rbac_isolation import make_institution


def test_csv_safe_cell_escapes_formula_prefixes_and_leading_whitespace():
    for raw in ("=2+5", "+2+5", "-2+5", "@SUM(A1:A9)", "|calc", "%calc", "\t=2+5", "  =2+5", " @SUM(A1)"):
        escaped = csv_safe_cell(raw)
        assert escaped.startswith("'"), (raw, escaped)
        assert not escaped.lstrip("' \t").startswith(("=", "+", "-", "@", "|", "%")) or escaped[0] == "'"
    assert csv_safe_cell("Computer Science") == "Computer Science"
    assert csv_safe_cell("student@example.com") == "student@example.com"
    assert csv_safe_cell(None) == ""
    assert csv_safe_cell(2027) == 2027  # numbers stay numeric
    assert csv_safe_cell(-3.5) == -3.5


def test_report_csv_escapes_department_and_name(client, admin_headers):
    inst = make_institution(client, admin_headers, "CSV-A")
    register_student(
        client,
        email="csv-student@example.com",
        name="  @SUM(1+1) Student",
        institution_code=inst["join_code"],
    )
    db = SessionLocal()
    dept = Department(institution_id=uuid.UUID(inst["id"]), name="  =2+5+cmd|' /C calc'!A0", code="EVIL")
    db.add(dept)
    db.flush()
    user = db.query(User).filter_by(email="csv-student@example.com").one()
    membership = db.query(InstitutionMembership).filter_by(user_id=user.id).one()
    membership.department_id = dept.id
    profile = db.query(StudentProfile).filter_by(user_id=user.id).one()
    profile.primary_target_role = "Software Developer"
    db.commit()
    db.close()

    res = client.get("/api/v1/analytics/report.csv", headers=admin_headers)
    assert res.status_code == 200, res.text
    rows = list(csv.reader(io.StringIO(res.text)))
    header, row = rows[0], rows[1]
    cells = dict(zip(header, row, strict=True))
    assert cells["department"].startswith("'"), cells
    assert cells["student_name"].startswith("'"), cells
    # No cell may begin (after whitespace) with a formula trigger.
    for cell in row:
        assert cell.lstrip(" \t\r\n")[:1] not in ("=", "+", "-", "@", "|", "%"), row
