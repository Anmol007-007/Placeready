from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

# One engine for the whole app. It manages the pool of database connections.
engine = create_engine(settings.database_url)

# A factory that makes a new Session (one unit of work) each time it's called.
SessionLocal = sessionmaker(bind=engine)


def get_db() -> Iterator[Session]:
    # FastAPI runs this for each request. The "yield" gives the session to the route,
    # then the "finally" closes it, even if the route raised an error.
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()