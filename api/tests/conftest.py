from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.core.security import create_session_token
from app.db.base import Base
from app.db.models import Batch, MockTest, MockTestQuestion, Question, User
from app.db.session import get_db
from app.main import app

# Tests use their own database so they never wipe your development data.
SERVER_URL = settings.database_url.rsplit("/", 1)[0]
TEST_DB = f"{settings.postgres_db}_test"
TEST_URL = f"{SERVER_URL}/{TEST_DB}"
ADMIN_URL = f"{SERVER_URL}/postgres"
TABLES = "users, batches, questions, tests, test_questions, attempts, attempt_answers, events"


class World:
    # A plain container for the sample data one test needs.
    pass


@pytest.fixture(scope="session")
def engine():
    admin = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.execute(text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": TEST_DB}).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{TEST_DB}"'))
    admin.dispose()

    # lock_timeout: if a test waits on a lock for more than 5 seconds, it fails with a message
    # naming the lock, instead of running for minutes.
    eng = create_engine(TEST_URL, pool_pre_ping=True, connect_args={"options": "-c lock_timeout=5000"})
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture
def db(engine):
    session = sessionmaker(bind=engine)()
    with engine.begin() as conn:
        conn.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
    yield session
    session.close()


@pytest.fixture
def client(engine):
    SessionForApp = sessionmaker(bind=engine)

    def override_get_db():
        session = SessionForApp()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def auth():
    # Returns the header a given user would send.
    def make(user_id: int) -> dict:
        return {"Authorization": f"Bearer {create_session_token(user_id)}"}
    return make


@pytest.fixture
def world(db):
    w = World()
    w.batch = Batch(name="CSE-AIDS 2027", year=2027)
    db.add(w.batch)
    db.flush()

    w.trainer = User(google_sub="trainer-sub", email="trainer@example.com", name="Trainer", role="trainer")
    w.student = User(google_sub="student-sub", email="student@example.com", name="Student",
                     role="student", batch_id=w.batch.id)
    w.outsider = User(google_sub="outsider-sub", email="outsider@example.com", name="Outsider", role="student")
    db.add_all([w.trainer, w.student, w.outsider])
    db.flush()

    # Five questions; the correct option cycles through positions 0, 1, 2.
    w.questions = []
    for i in range(5):
        question = Question(topic="Arrays", difficulty="easy", stem=f"Question {i}",
                            options=["Alpha", "Beta", "Gamma"], correct_option=i % 3,
                            explanation=f"Explanation {i}", created_by=w.trainer.id)
        db.add(question)
        w.questions.append(question)
    db.flush()

    now = datetime.now(timezone.utc)
    w.test = MockTest(title="Practice 1", duration_minutes=10,
                      opens_at=now - timedelta(hours=1), closes_at=now + timedelta(days=1),
                      batch_id=w.batch.id, created_by=w.trainer.id)
    db.add(w.test)
    db.flush()
    for position, question in enumerate(w.questions, start=1):
        db.add(MockTestQuestion(test_id=w.test.id, question_id=question.id, position=position))
    db.commit()
    return w