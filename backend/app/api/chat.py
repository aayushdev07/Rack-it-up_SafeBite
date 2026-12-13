from __future__ import annotations

from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.database.session import get_db
from app.models import User
from app.services.common import get_profile, profile_dict
from app.services.rag_services import ask_knowledge_base

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    category: Optional[Literal["food_safety", "nutrition"]] = None
    top_k: int = Field(default=5, ge=1, le=10)
    history: list[ChatMessage] = Field(default_factory=list)


@router.post("/ask")
def chat_ask(
    req: ChatRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        prof = profile_dict(get_profile(db, user))
        return ask_knowledge_base(
            question=req.question,
            profile=prof,
            category=req.category,
            history=[m.model_dump() for m in req.history],
            top_k=req.top_k,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))