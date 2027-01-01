from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Attempt, AttemptAnswer, Event, MockTestQuestion, Question


def score_attempt(db: Session, attempt: Attempt) -> int:
    # One query: every question in the test, with the student's saved answer (or None).
    rows = db.execute(
        select(Question.correct_option, AttemptAnswer.selected_option)
        .join(MockTestQuestion, MockTestQuestion.question_id == Question.id)
        .outerjoin(
            AttemptAnswer,
            (AttemptAnswer.question_id == Question.id) & (AttemptAnswer.attempt_id == attempt.id),
        )
        .where(MockTestQuestion.test_id == attempt.test_id)
    ).all()
    return sum(1 for correct, chosen in rows if chosen is not None and chosen == correct)


def finalize(db: Session, attempt: Attempt, submitted_at: datetime) -> None:
    attempt.score = score_attempt(db, attempt)
    attempt.status = "submitted"
    attempt.submitted_at = submitted_at
    db.add(Event(user_id=attempt.user_id, name="test_submitted",
                 props={"attempt_id": attempt.id, "score": attempt.score}))


def finalize_if_expired(db: Session, attempt: Attempt, now: datetime) -> bool:
    # Any route that sees an expired attempt calls this. The score is recorded once, then saved.
    if attempt.status == "in_progress" and now >= attempt.deadline_at:
        finalize(db, attempt, attempt.deadline_at)
        db.commit()
        return True
    return False