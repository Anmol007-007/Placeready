from datetime import datetime, timedelta, timezone

import jwt
import pytest
from pydantic import ValidationError

from app.config import settings
from app.core.security import create_session_token, decode_session_token
from app.routers.questions import QuestionIn
from app.routers.tests import MockTestIn
from app.services.shuffle import option_order, question_order


def test_option_order_is_a_full_shuffle():
    assert sorted(option_order(attempt_id=7, question_id=3, option_count=4)) == [0, 1, 2, 3]


def test_same_attempt_always_gets_the_same_order():
    assert option_order(7, 3, 4) == option_order(7, 3, 4)
    assert question_order(7, [1, 2, 3, 4, 5]) == question_order(7, [1, 2, 3, 4, 5])


def test_different_attempts_get_different_orders():
    orders = {tuple(option_order(attempt, 3, 4)) for attempt in range(1, 20)}
    assert len(orders) > 1


def test_session_token_round_trip():
    assert decode_session_token(create_session_token(42))["sub"] == "42"


def test_changed_token_is_rejected():
    head, payload, signature = create_session_token(42).split(".")
    changed = ("A" if signature[0] != "A" else "B") + signature[1:]
    with pytest.raises(jwt.PyJWTError):
        decode_session_token(f"{head}.{payload}.{changed}")


def test_expired_token_is_rejected():
    past = datetime.now(timezone.utc) - timedelta(minutes=1)
    token = jwt.encode({"sub": "42", "iat": past, "exp": past}, settings.session_secret, algorithm="HS256")
    with pytest.raises(jwt.ExpiredSignatureError):
        decode_session_token(token)


def test_question_with_out_of_range_answer_is_refused():
    with pytest.raises(ValidationError):
        QuestionIn(topic="Arrays", difficulty="easy", stem="x", options=["a", "b"], correct_option=5)


def test_question_with_identical_options_is_refused():
    with pytest.raises(ValidationError):
        QuestionIn(topic="Arrays", difficulty="easy", stem="x", options=["a", "a"], correct_option=0)


def test_test_that_closes_before_it_opens_is_refused():
    now = datetime.now(timezone.utc)
    with pytest.raises(ValidationError):
        MockTestIn(title="t", duration_minutes=5, opens_at=now,
                   closes_at=now - timedelta(hours=1), batch_id=1, question_ids=[1])