from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import AttemptAnswer, MockTestQuestion, Question, User
from app.db.session import get_db
from app.routers.answers import get_own_attempt
from app.routers.deps import require_roles
from app.services.scoring import finalize, finalize_if_expired

router = APIRouter(prefix="/attempts", tags=["results"])


class ResultOut(BaseModel):
    attempt_id: int
    status: str
    score: int | None
    total: int
    submitted_at: datetime | None


class ReviewItemOut(BaseModel):
    question_id: int
    stem: str
    your_answer: str | None  # the text of the option the student chose
    correct_answer: str
    is_correct: bool
    explanation: str | None


class ReviewOut(BaseModel):
    attempt_id: int
    score: int
    total: int
    items: list[ReviewItemOut]


def result_of(db: Session, attempt) -> ResultOut:
    total = db.scalar(
        select(func.count()).select_from(MockTestQuestion).where(MockTestQuestion.test_id == attempt.test_id)
    )
    return ResultOut(
        attempt_id=attempt.id,
        status=attempt.status,
        score=attempt.score,
        total=total,
        submitted_at=attempt.submitted_at,
    )


@router.post("/{attempt_id}/submit", response_model=ResultOut)
def submit_attempt(
    attempt_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("student")),
) -> ResultOut:
    # The row lock makes a second submit wait, then see the first one's result.
    attempt = get_own_attempt(db, attempt_id, user, lock=True)
    now = datetime.now(timezone.utc)
    if attempt.status == "in_progress":
        # A late submit is recorded at the deadline, and it counts only the answers saved before that.
        finalize(db, attempt, min(now, attempt.deadline_at))
        db.commit()
    # Submitting again changes nothing and returns the same result.
    return result_of(db, attempt)


@router.get("/{attempt_id}/review", response_model=ReviewOut)
def review_attempt(
    attempt_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("student")),
) -> ReviewOut:
    attempt = get_own_attempt(db, attempt_id, user)
    finalize_if_expired(db, attempt, datetime.now(timezone.utc))
    if attempt.status != "submitted":
        raise HTTPException(status_code=409, detail="Submit the test before reviewing it")

    rows = db.execute(
        select(Question, AttemptAnswer.selected_option)
        .join(MockTestQuestion, MockTestQuestion.question_id == Question.id)
        .outerjoin(
            AttemptAnswer,
            (AttemptAnswer.question_id == Question.id) & (AttemptAnswer.attempt_id == attempt.id),
        )
        .where(MockTestQuestion.test_id == attempt.test_id)
        .order_by(MockTestQuestion.position)
    ).all()

    items = [
        ReviewItemOut(
            question_id=question.id,
            stem=question.stem,
            your_answer=question.options[chosen] if chosen is not None else None,
            correct_answer=question.options[question.correct_option],
            is_correct=chosen == question.correct_option,
            explanation=question.explanation,
        )
        for question, chosen in rows
    ]
    return ReviewOut(attempt_id=attempt.id, score=attempt.score, total=len(items), items=items)