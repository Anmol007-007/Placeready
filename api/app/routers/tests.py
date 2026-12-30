from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import AwareDatetime, BaseModel, Field, model_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Batch, MockTest, MockTestQuestion, Question, User
from app.db.session import get_db
from app.routers.deps import require_roles

router = APIRouter(prefix="/tests", tags=["tests"])


class MockTestIn(BaseModel):
    # The body a trainer sends to create a test.
    title: str = Field(min_length=1, max_length=200)
    duration_minutes: int = Field(ge=1, le=180)
    opens_at: AwareDatetime   # "aware" means the time must include a time zone
    closes_at: AwareDatetime
    batch_id: int
    question_ids: list[int] = Field(min_length=1, max_length=100)  # in the order to show them

    @model_validator(mode="after")
    def check_rules(self) -> "MockTestIn":
        if self.closes_at <= self.opens_at:
            raise ValueError("closes_at must be later than opens_at")
        if len(set(self.question_ids)) != len(self.question_ids):
            raise ValueError("question_ids must not repeat")
        return self


class MockTestOut(BaseModel):
    # What the trainer gets back.
    id: int
    title: str
    duration_minutes: int
    opens_at: datetime
    closes_at: datetime
    batch_id: int
    question_count: int


class StudentTestOut(BaseModel):
    # What a student sees in the list. It contains no questions and no answers.
    id: int
    title: str
    duration_minutes: int
    opens_at: datetime
    closes_at: datetime
    question_count: int
    is_open: bool


@router.post("", response_model=MockTestOut, status_code=status.HTTP_201_CREATED)
def create_test(
    body: MockTestIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("trainer", "admin")),
) -> MockTestOut:
    # Check that everything the request points to really exists.
    if db.get(Batch, body.batch_id) is None:
        raise HTTPException(status_code=422, detail="That batch does not exist")

    usable_ids = set(
        db.scalars(
            select(Question.id).where(Question.id.in_(body.question_ids), Question.is_active)
        )
    )
    missing = [qid for qid in body.question_ids if qid not in usable_ids]
    if missing:
        raise HTTPException(status_code=422, detail=f"Unknown or inactive question ids: {missing}")

    test = MockTest(
        title=body.title,
        duration_minutes=body.duration_minutes,
        opens_at=body.opens_at,
        closes_at=body.closes_at,
        batch_id=body.batch_id,
        created_by=user.id,
    )
    db.add(test)
    db.flush()  # gives test.id without saving permanently yet

    for position, question_id in enumerate(body.question_ids, start=1):
        db.add(MockTestQuestion(test_id=test.id, question_id=question_id, position=position))

    db.commit()  # the test and all its question links are saved together

    return MockTestOut(
        id=test.id,
        title=test.title,
        duration_minutes=test.duration_minutes,
        opens_at=test.opens_at,
        closes_at=test.closes_at,
        batch_id=test.batch_id,
        question_count=len(body.question_ids),
    )


@router.get("", response_model=list[StudentTestOut])
def list_my_tests(
    db: Session = Depends(get_db),
    user: User = Depends(require_roles("student")),
) -> list[StudentTestOut]:
    if user.batch_id is None:
        return []

    now = datetime.now(timezone.utc)
    # One query that fetches each test together with its number of questions.
    rows = db.execute(
        select(MockTest, func.count(MockTestQuestion.question_id))
        .join(MockTestQuestion, MockTestQuestion.test_id == MockTest.id)
        .where(MockTest.batch_id == user.batch_id, MockTest.closes_at > now)
        .group_by(MockTest.id)
        .order_by(MockTest.opens_at)
    ).all()

    return [
        StudentTestOut(
            id=test.id,
            title=test.title,
            duration_minutes=test.duration_minutes,
            opens_at=test.opens_at,
            closes_at=test.closes_at,
            question_count=question_count,
            is_open=test.opens_at <= now,
        )
        for test, question_count in rows
    ]