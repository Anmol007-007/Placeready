from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Batch(Base):
    # A group of students who train together, e.g. "CSE-AIDS 2027".
    __tablename__ = "batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    year: Mapped[int]


class User(Base):
    # Anyone who signs in: students, trainers and admins.
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("role IN ('student', 'trainer', 'admin')", name="users_role_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    google_sub: Mapped[str] = mapped_column(String(255), unique=True)  # Google's permanent ID for this person
    email: Mapped[str] = mapped_column(String(255))
    name: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20))
    batch_id: Mapped[int | None] = mapped_column(ForeignKey("batches.id"))  # trainers may have no batch
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Question(Base):
    # One multiple-choice question in the question bank.
    __tablename__ = "questions"
    __table_args__ = (
        CheckConstraint("difficulty IN ('easy', 'medium', 'hard')", name="questions_difficulty_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    topic: Mapped[str] = mapped_column(String(100))  # e.g. "Arrays", "DBMS"
    difficulty: Mapped[str] = mapped_column(String(10))
    stem: Mapped[str] = mapped_column(Text)  # the question text
    options: Mapped[list[str]] = mapped_column(JSONB)  # e.g. ["A", "B", "C", "D"]
    correct_option: Mapped[int]  # position of the right answer in options, starting at 0
    explanation: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))
    is_active: Mapped[bool] = mapped_column(server_default=text("true"))


class MockTest(Base):
    # A timed test for one batch. Stored in the "tests" table.
    __tablename__ = "tests"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    duration_minutes: Mapped[int]
    opens_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closes_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    batch_id: Mapped[int] = mapped_column(ForeignKey("batches.id"))
    created_by: Mapped[int] = mapped_column(ForeignKey("users.id"))


class MockTestQuestion(Base):
    # Links questions to a test and records their order. Stored in "test_questions".
    __tablename__ = "test_questions"

    test_id: Mapped[int] = mapped_column(ForeignKey("tests.id", ondelete="CASCADE"), primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"), primary_key=True)
    position: Mapped[int]

class Attempt(Base):
    # One student's single sitting of one test.
    __tablename__ = "attempts"
    __table_args__ = (
        UniqueConstraint("user_id", "test_id", name="attempts_one_per_student"),
        CheckConstraint("status IN ('in_progress', 'submitted')", name="attempts_status_valid"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    test_id: Mapped[int] = mapped_column(ForeignKey("tests.id"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    deadline_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # empty until submitted
    score: Mapped[int | None]  # empty until scored
    status: Mapped[str] = mapped_column(String(20), server_default="in_progress")


class AttemptAnswer(Base):
    # The saved answer to one question within one attempt.
    __tablename__ = "attempt_answers"

    attempt_id: Mapped[int] = mapped_column(ForeignKey("attempts.id", ondelete="CASCADE"), primary_key=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("questions.id"), primary_key=True)
    selected_option: Mapped[int | None]  # empty means "not answered"
    time_spent_sec: Mapped[int] = mapped_column(server_default=text("0"))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Event(Base):
    # A record of something that happened, used later to measure real usage.
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(50))  # e.g. "test_started"
    props: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())