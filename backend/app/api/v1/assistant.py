import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.permissions import ai_rate_limit, require_roles
from app.db.session import get_db
from app.models.entities import Role, User
from app.models.platform import Conversation, Message
from app.schemas.platform import ChatIn, ConversationIn
from app.services.intelligence import mentor_answer, mentor_plan
from app.services.rag import answer_question

router = APIRouter(tags=["assistant"])
student_only = require_roles(Role.student)


def _own_conversation(db: Session, user: User, conversation_id: uuid.UUID) -> Conversation:
    conversation = db.get(Conversation, conversation_id)
    if not conversation or conversation.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversation not found")
    return conversation


def _conversation_out(db: Session, conversation: Conversation, with_messages: bool = False) -> dict:
    data = {
        "id": str(conversation.id),
        "title": conversation.title,
        "created_at": conversation.created_at.isoformat() if conversation.created_at else None,
        "updated_at": conversation.updated_at.isoformat() if conversation.updated_at else None,
    }
    if with_messages:
        messages = db.scalars(
            select(Message).where(Message.conversation_id == conversation.id).order_by(Message.created_at)
        ).all()
        data["messages"] = [
            {
                "id": str(m.id),
                "role": m.role,
                "content": m.content,
                "citations": m.citations,
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in messages
        ]
    return data


@router.post("/assistant/conversations", status_code=status.HTTP_201_CREATED)
def create_conversation(
    payload: ConversationIn, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    conversation = Conversation(user_id=user.id, title=payload.title or "Career conversation")
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return _conversation_out(db, conversation, with_messages=True)


@router.get("/assistant/conversations")
def list_conversations(user: User = Depends(student_only), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(Conversation).where(Conversation.user_id == user.id).order_by(Conversation.updated_at.desc())
    )
    return [_conversation_out(db, r) for r in rows]


@router.get("/assistant/conversations/{conversation_id}")
def get_conversation(
    conversation_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    return _conversation_out(db, _own_conversation(db, user, conversation_id), with_messages=True)


@router.delete("/assistant/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: uuid.UUID, user: User = Depends(student_only), db: Session = Depends(get_db)
):
    conversation = _own_conversation(db, user, conversation_id)
    for message in db.scalars(select(Message).where(Message.conversation_id == conversation.id)):
        db.delete(message)
    db.delete(conversation)
    db.commit()
    return None


@router.post("/assistant/conversations/{conversation_id}/messages", dependencies=[Depends(ai_rate_limit)])
def chat(
    conversation_id: uuid.UUID,
    payload: ChatIn,
    user: User = Depends(student_only),
    db: Session = Depends(get_db),
):
    conversation = _own_conversation(db, user, conversation_id)
    db.add(Message(conversation_id=conversation.id, role="user", content=payload.message))
    db.commit()
    result = answer_question(db, user.id, payload.message)
    db.add(
        Message(
            conversation_id=conversation.id,
            role="assistant",
            content=result["answer"],
            citations=result["citations"],
        )
    )
    if conversation.title == "Career conversation":
        conversation.title = payload.message[:80]
    db.commit()
    return {
        "answer": result["answer"],
        "citations": result["citations"],
        "grounded": result["grounded"],
        "engine": result.get("engine"),
        "note": result.get("note"),
        "conversation": _conversation_out(db, conversation, with_messages=True),
    }


class MentorAskIn(BaseModel):
    question: str = Field(min_length=2, max_length=1000)
    # Bounded history: at most 6 turns, each at most 1000 chars.
    history: list[str] = Field(default_factory=list, max_length=6)

    @field_validator("history")
    @classmethod
    def _cap_history_items(cls, value: list[str]) -> list[str]:
        if any(len(item) > 1000 for item in value):
            raise ValueError("history items must be at most 1000 characters")
        return value


@router.get("/assistant/mentor", dependencies=[Depends(ai_rate_limit)])
def mentor(user: User = Depends(student_only), db: Session = Depends(get_db)):
    """Phase 2 career mentor: provenance-labelled facts + weekly plan."""
    return mentor_plan(db, user)


@router.post("/assistant/mentor/ask", dependencies=[Depends(ai_rate_limit)])
def mentor_ask(payload: MentorAskIn, user: User = Depends(student_only), db: Session = Depends(get_db)):
    return mentor_answer(db, user, payload.question, payload.history)
