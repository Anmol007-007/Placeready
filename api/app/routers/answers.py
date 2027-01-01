from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.db.models import Attempt, AttemptAnswer, MockTestQuestion, Question, User
from app.db.session import get_db
from app.routers.deps import require_roles
from app.services.scoring import finalize_if_expired
from app.services.shuffle import option_order

router = APIRouter(prefix="/attempts", tags=["answers"])


class AnswerIn(BaseModel):
    question_id: int
    # The position the student sees on screen. None clears the answer.
    selected_option: int | None = Field(default=None, ge=0)
    # Total seconds spent on this question so far (not the extra since last save).
    time_spent_sec: int = Field(default=0, ge=0, le=3600)


class AnswersIn(BaseModel):
    answers: list[AnswerIn] = Field(max_length=100)

    @model_validator(mode="after")
    def no_repeats(self) -> "AnswersIn":
        ids = [item.question_id for item in self.answers]
        if len(set(ids)) != len(ids):
            raise ValueError("Each question may appear only once per save")
        return self


class SavedAnswerOut(BaseModel):
    question_id: int
    selected_option: int | None  # the position as the student sees it
    time_spent_sec: int


class SavedAnswersOut(BaseModel):
    attempt_id: int
    seconds_left: int
    answers: list[SavedAnswerOut]


def get_own_attempt(db: Session, attempt_id: int, user: User, lock: bool = False) -> Attempt:
    query = select(Attempt).where(Attempt.id == attempt_id)
    if lock:
        query = query.with_for_update()  # other requests for this attempt wait until we finish
    attempt = db.scalar(query)
    # Same answer for "not yours" and "does not exist", so attempt ids reveal nothing.
    if attempt is None or attempt.user_id != user.id:
        raise HTTPException(status_code=404, detail="Attempt not found")
    return attempt


def questions_in_test(db: Session, test_id: int) -> dict[int, Question]:
    rows = db.scalars(
        select(Question)
        .join(MockTestQuestion, MockTestQuestion.question_id == Question.id)
        .where(MockTestQuestion.test_id == test_id)
    ).all()
    return {question.id: question for question in rows}


@router.put("/{attempt_id}/answers")
def save_answers(
    attempt_id: int,
    body: AnswersIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("student")),
) -> dict:
    attempt = get_own_attempt(db, attempt_id, user, lock=True)
    now = datetime.now(timezone.utc)
    if attempt.status == "submitted":
        raise HTTPException(status_code=409, detail="You have already submitted this test")
    if now >= attempt.deadline_at:
        finalize_if_expired(db, attempt, now)  # records the score from saved answers
        raise HTTPException(status_code=409, detail="Your time for this test is over")

    questions = questions_in_test(db, attempt.test_id)
    rows = []
    for item in body.answers:
        question = questions.get(item.question_id)
        if question is None:
            raise HTTPException(status_code=422, detail=f"Question {item.question_id} is not in this test")

        original = None
        if item.selected_option is not None:
            if item.selected_option >= len(question.options):
                raise HTTPException(status_code=422, detail=f"Question {item.question_id} has no option {item.selected_option}")
            # Convert the shown position back to the original position before storing.
            order = option_order(attempt.id, question.id, len(question.options))
            original = order[item.selected_option]

        rows.append({
            "attempt_id": attempt.id,
            "question_id": question.id,
            "selected_option": original,
            "time_spent_sec": item.time_spent_sec,
            "updated_at": now,
        })

    if rows:
        # Insert new answers, or update the existing row for the same question.
        stmt = insert(AttemptAnswer).values(rows)
        stmt = stmt.on_conflict_do_update(
            index_elements=["attempt_id", "question_id"],
            set_={
                "selected_option": stmt.excluded.selected_option,
                "time_spent_sec": stmt.excluded.time_spent_sec,
                "updated_at": stmt.excluded.updated_at,
            },
        )
        db.execute(stmt)
        db.commit()
    return {"saved": len(rows)}


@router.get("/{attempt_id}/answers", response_model=SavedAnswersOut)
def get_saved_answers(
    attempt_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("student")),
) -> SavedAnswersOut:
    # Used after a page refresh so the student sees their earlier choices again.
    attempt = get_own_attempt(db, attempt_id, user)
    now = datetime.now(timezone.utc)
    questions = questions_in_test(db, attempt.test_id)

    saved = db.scalars(select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id)).all()
    answers = []
    for row in saved:
        shown = None
        if row.selected_option is not None:
            question = questions[row.question_id]
            order = option_order(attempt.id, question.id, len(question.options))
            shown = order.index(row.selected_option)  # reverse the shuffle
        answers.append(SavedAnswerOut(
            question_id=row.question_id,
            selected_option=shown,
            time_spent_sec=row.time_spent_sec,
        ))

    return SavedAnswersOut(
        attempt_id=attempt.id,
        seconds_left=max(0, int((attempt.deadline_at - now).total_seconds())),
        answers=answers,
    )