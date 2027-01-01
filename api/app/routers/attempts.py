from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.db.models import Attempt, Event, MockTest, MockTestQuestion, Question, User
from app.db.session import get_db
from app.routers.deps import require_roles
from app.services.scoring import finalize_if_expired
from app.services.shuffle import option_order, question_order

router = APIRouter(tags=["attempts"])


class StudentQuestionOut(BaseModel):
    # A question as a student sees it: no correct_option and no explanation.
    question_id: int
    topic: str
    difficulty: str
    stem: str
    options: list[str]


class StartOut(BaseModel):
    attempt_id: int
    test_id: int
    started_at: datetime
    deadline_at: datetime
    seconds_left: int
    questions: list[StudentQuestionOut]


def find_attempt(db: Session, user_id: int, test_id: int) -> Attempt | None:
    return db.scalar(
        select(Attempt).where(Attempt.user_id == user_id, Attempt.test_id == test_id)
    )


def create_attempt(db: Session, user_id: int, test: MockTest, now: datetime) -> Attempt:
    # The deadline is the test duration, but never later than the test's closing time.
    deadline = min(now + timedelta(minutes=test.duration_minutes), test.closes_at)
    test_id = test.id
    attempt = Attempt(user_id=user_id, test_id=test_id, started_at=now, deadline_at=deadline)
    try:
        db.add(attempt)
        db.flush()  # gives attempt.id, and fails here if an attempt already exists
        db.add(Event(user_id=user_id, name="test_started",
                     props={"test_id": test_id, "attempt_id": attempt.id}))
        db.commit()  # the attempt and the event are saved together
    except IntegrityError:
        # Another request created the attempt a moment earlier. Use that one.
        db.rollback()
        existing = find_attempt(db, user_id, test_id)
        if existing is None:
            raise
        return existing
    return attempt


def questions_for(db: Session, attempt: Attempt) -> list[StudentQuestionOut]:
    rows = db.scalars(
        select(Question)
        .join(MockTestQuestion, MockTestQuestion.question_id == Question.id)
        .where(MockTestQuestion.test_id == attempt.test_id)
        .order_by(MockTestQuestion.position)
    ).all()
    by_id = {question.id: question for question in rows}

    result = []
    for question_id in question_order(attempt.id, list(by_id)):
        question = by_id[question_id]
        order = option_order(attempt.id, question.id, len(question.options))
        result.append(
            StudentQuestionOut(
                question_id=question.id,
                topic=question.topic,
                difficulty=question.difficulty,
                stem=question.stem,
                options=[question.options[i] for i in order],
            )
        )
    return result


@router.post("/tests/{test_id}/start", response_model=StartOut)
def start_test(
    test_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("student")),
) -> StartOut:
    test = db.get(MockTest, test_id)
    # Same answer for "no such test" and "not your batch", so nothing is revealed.
    if test is None or test.batch_id != user.batch_id:
        raise HTTPException(status_code=404, detail="Test not found")

    now = datetime.now(timezone.utc)
    attempt = find_attempt(db, user.id, test.id)

    if attempt is None:
        if now < test.opens_at:
            raise HTTPException(status_code=409, detail="This test is not open yet")
        if now >= test.closes_at:
            raise HTTPException(status_code=409, detail="This test has closed")
        attempt = create_attempt(db, user.id, test, now)

    if attempt.status == "submitted":
        raise HTTPException(status_code=409, detail="You have already submitted this test")
    if now >= attempt.deadline_at:
        finalize_if_expired(db, attempt, now)  # record the score from saved answers
        raise HTTPException(status_code=409, detail="Your time for this test is over")

    return StartOut(
        attempt_id=attempt.id,
        test_id=attempt.test_id,
        started_at=attempt.started_at,
        deadline_at=attempt.deadline_at,
        seconds_left=max(0, int((attempt.deadline_at - now).total_seconds())),
        questions=questions_for(db, attempt),
    )