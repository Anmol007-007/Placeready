from typing import Literal

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Question, User
from app.db.session import get_db
from app.routers.deps import require_roles

router = APIRouter(prefix="/questions", tags=["questions"])

# Only trainers and admins may use these routes. Students receive 403.
trainer_only = require_roles("trainer", "admin")


class QuestionIn(BaseModel):
    # The body a trainer sends. Pydantic checks types and lengths before our code runs.
    topic: str = Field(min_length=1, max_length=100)
    difficulty: Literal["easy", "medium", "hard"]
    stem: str = Field(min_length=1)
    options: list[str] = Field(min_length=2, max_length=6)
    correct_option: int = Field(ge=0)
    explanation: str | None = None

    @model_validator(mode="after")
    def check_options(self) -> "QuestionIn":
        # Rules that depend on more than one field, which Field() can't express.
        if any(not option.strip() for option in self.options):
            raise ValueError("Every option must contain text")
        if len({option.strip() for option in self.options}) != len(self.options):
            raise ValueError("Two options are identical")
        if self.correct_option >= len(self.options):
            raise ValueError("correct_option must be the position of one of the options")
        return self


class QuestionOut(BaseModel):
    # What trainers receive. It includes correct_option, so students must never get this model.
    model_config = ConfigDict(from_attributes=True)

    id: int
    topic: str
    difficulty: str
    stem: str
    options: list[str]
    correct_option: int
    explanation: str | None
    is_active: bool


@router.post("", response_model=QuestionOut, status_code=status.HTTP_201_CREATED)
def create_question(
    body: QuestionIn,
    db: Session = Depends(get_db),
    user: User = Depends(trainer_only),
) -> QuestionOut:
    question = Question(
        topic=body.topic,
        difficulty=body.difficulty,
        stem=body.stem,
        options=body.options,
        correct_option=body.correct_option,
        explanation=body.explanation,
        created_by=user.id,  # the server records who wrote it, never the browser
    )
    db.add(question)
    db.commit()
    db.refresh(question)  # reload the row so it includes the new id
    return QuestionOut.model_validate(question)


@router.get("", response_model=list[QuestionOut])
def list_questions(
    db: Session = Depends(get_db),
    user: User = Depends(trainer_only),
) -> list[QuestionOut]:
    questions = db.scalars(select(Question).order_by(Question.id)).all()
    return [QuestionOut.model_validate(q) for q in questions]