"""Regression: account self-deletion returned 409 after normal activity.

Root cause: refresh_tokens.replaced_by_id is a self-referential FK with
no ondelete rule; deleting a user whose tokens had rotated violated the
FK (IntegrityError -> 409). Deletion now removes/anonymises the explicit
dependency closure.
"""

import uuid

from sqlalchemy import func, select

from app.db.session import SessionLocal
from app.models.ecosystem import Community, CommunityPost, EmailDelivery, PostComment
from app.models.entities import AuditLog, RefreshToken, User
from app.models.platform import Conversation, Interview, Message, Resume
from tests.conftest import auth_headers, register_student

PASSWORD = "RiverStone42!"


def _count(db, model, **where):
    stmt = select(func.count()).select_from(model)
    for key, value in where.items():
        stmt = stmt.where(getattr(model, key) == value)
    return db.scalar(stmt) or 0


def test_delete_account_after_rich_activity(client):
    body = register_student(client, email="delete-me@example.com", password=PASSWORD)
    headers = auth_headers(body)
    other = register_student(client, email="keep-me@example.com", password=PASSWORD)
    other_id = uuid.UUID(other["user"]["id"])
    user_id = uuid.UUID(body["user"]["id"])

    # Rotate the refresh token (creates the replaced_by chain that 409'd).
    assert client.post("/api/v1/auth/refresh", json={}).status_code == 200

    db = SessionLocal()
    resume = Resume(
        user_id=user_id,
        filename="cv.pdf",
        content_type="application/pdf",
        size_bytes=10,
        storage_key=f"{user_id}/cv.pdf",
        sha256="a" * 64,
        status="processed",
    )
    interview = Interview(user_id=user_id, category="Web Development")
    conversation = Conversation(user_id=user_id, title="Mentor")
    community = Community(name="Audit Community", slug=f"audit-{uuid.uuid4().hex[:8]}")
    db.add_all([resume, interview, conversation, community])
    db.flush()
    db.add(Message(conversation_id=conversation.id, role="user", content="hello"))
    post = CommunityPost(
        community_id=community.id, author_id=user_id, title="Mine", body="post"
    )
    other_post = CommunityPost(
        community_id=community.id, author_id=other_id, title="Theirs", body="post"
    )
    db.add_all([post, other_post])
    db.flush()
    # Other user's comment on my post (goes with the post) and on their
    # own post (must survive).
    db.add(PostComment(post_id=post.id, author_id=other_id, body="on mine"))
    db.add(PostComment(post_id=other_post.id, author_id=other_id, body="on theirs"))
    db.add(
        EmailDelivery(
            recipient="delete-me@example.com", kind="verify_email",
            provider="console", status="console",
        )
    )
    db.add(AuditLog(actor_id=user_id, action="test.action", target="x", metadata_json={}))
    db.commit()
    db.close()

    wrong = client.request(
        "DELETE", "/api/v1/users/me", headers=headers, json={"password": "WrongPass123!"}
    )
    assert wrong.status_code == 400

    res = client.request(
        "DELETE", "/api/v1/users/me", headers=headers, json={"password": PASSWORD}
    )
    assert res.status_code == 204, res.text

    db = SessionLocal()
    assert db.get(User, user_id) is None
    assert _count(db, RefreshToken, user_id=user_id) == 0
    assert _count(db, Resume, user_id=user_id) == 0
    assert _count(db, Interview, user_id=user_id) == 0
    assert _count(db, Conversation, user_id=user_id) == 0
    assert _count(db, CommunityPost, author_id=user_id) == 0
    assert _count(db, EmailDelivery, recipient="delete-me@example.com") == 0
    # Audit integrity: log survives, actor anonymised.
    log = db.scalar(select(AuditLog).where(AuditLog.action == "test.action"))
    assert log is not None and log.actor_id is None
    delete_log = db.scalar(select(AuditLog).where(AuditLog.action == "account.delete"))
    assert delete_log is not None and delete_log.actor_id is None
    # Other user and their independent content untouched.
    assert db.get(User, other_id) is not None
    assert _count(db, CommunityPost, author_id=other_id) == 1
    assert _count(db, PostComment, author_id=other_id) == 1
    db.close()

    # Login after deletion fails; old access token no longer works.
    login = client.post(
        "/api/v1/auth/login", json={"email": "delete-me@example.com", "password": PASSWORD}
    )
    assert login.status_code == 401
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_delete_fresh_account_still_works(client):
    body = register_student(client, email="fresh-delete@example.com", password=PASSWORD)
    res = client.request(
        "DELETE", "/api/v1/users/me", headers=auth_headers(body), json={"password": PASSWORD}
    )
    assert res.status_code == 204, res.text
