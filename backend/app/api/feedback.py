"""Tester feedback for the hosted trial (not part of the screening workflow)."""

import re
from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.roles import Role, current_role
from app.db.models import Feedback
from app.db.session import get_db

router = APIRouter(prefix="/api/feedback", tags=["feedback"])

DB = Annotated[Session, Depends(get_db)]

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")
_PHONE = re.compile(r"(?<!\d)(\+84|0)[\s.\-]?\d{2,3}([\s.\-]?\d{3}){2}(?!\d)")


class FeedbackIn(BaseModel):
    page: str = Field(max_length=300)
    rating: int | None = Field(default=None, ge=1, le=5)
    message: str = Field(min_length=3, max_length=2000)


@router.post("")
def create_feedback(body: FeedbackIn, db: DB, role: Annotated[Role, Depends(current_role)]):
    if _EMAIL.search(body.message) or _PHONE.search(body.message):
        raise AppError("feedback_has_pii", "Góp ý có vẻ chứa email hoặc số điện thoại. Vui lòng bỏ thông tin cá nhân rồi gửi lại.", 400)
    fb = Feedback(role=role.value, page=body.page.strip()[:300], rating=body.rating, message=body.message.strip())
    db.add(fb)
    db.commit()
    return {"id": fb.id}


@router.get("")
def list_feedback(db: DB, _: Annotated[Role, Depends(current_role)]):
    rows = db.execute(select(Feedback).order_by(Feedback.id.desc())).scalars().all()
    return [{"id": f.id, "created_at": f.created_at, "role": f.role, "page": f.page, "rating": f.rating, "message": f.message}
            for f in rows]
