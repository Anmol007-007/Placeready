from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select, update

from app.db.models import Attempt, AttemptAnswer, Event, MockTest
from app.services.shuffle import option_order


def start(client, auth, user, world):
    return client.post(f"/tests/{world.test.id}/start", headers=auth(user.id))


def save(client, auth, user, attempt_id, pairs):
    return client.put(f"/attempts/{attempt_id}/answers", headers=auth(user.id), json={
        "answers": [{"question_id": q, "selected_option": s} for q, s in pairs]})


def shown_position(attempt_id, question, correct):
    # The position on screen that holds the right answer, or a wrong one.
    order = option_order(attempt_id, question.id, len(question.options))
    right = order.index(question.correct_option)
    return right if correct else (right + 1) % len(question.options)


def test_start_hides_answers(client, auth, world):
    response = start(client, auth, world.student, world)
    assert response.status_code == 200
    assert len(response.json()["questions"]) == 5
    assert "correct_option" not in response.text
    assert "explanation" not in response.text


def test_starting_twice_resumes_the_same_attempt(client, auth, world):
    first = start(client, auth, world.student, world).json()
    second = start(client, auth, world.student, world).json()
    assert first["attempt_id"] == second["attempt_id"]
    assert first["questions"] == second["questions"]


def test_student_outside_the_batch_gets_404(client, auth, world):
    assert start(client, auth, world.outsider, world).status_code == 404


def test_test_cannot_start_before_it_opens(client, db, auth, world):
    db.execute(update(MockTest).where(MockTest.id == world.test.id)
               .values(opens_at=datetime.now(timezone.utc) + timedelta(hours=1)))
    db.commit()
    assert start(client, auth, world.student, world).status_code == 409


def test_trainer_cannot_start_a_test(client, auth, world):
    assert start(client, auth, world.trainer, world).status_code == 403


def test_saved_answer_is_stored_as_the_original_position(client, db, auth, world):
    data = start(client, auth, world.student, world).json()
    attempt_id = data["attempt_id"]
    shown = data["questions"][0]
    question = next(q for q in world.questions if q.id == shown["question_id"])

    assert save(client, auth, world.student, attempt_id, [(question.id, 1)]).status_code == 200
    stored = db.scalar(select(AttemptAnswer.selected_option).where(
        AttemptAnswer.attempt_id == attempt_id, AttemptAnswer.question_id == question.id))
    assert shown["options"][1] == question.options[stored]
    assert stored == option_order(attempt_id, question.id, 3)[1]


def test_answer_for_a_question_outside_the_test_is_refused(client, auth, world):
    data = start(client, auth, world.student, world).json()
    assert save(client, auth, world.student, data["attempt_id"], [(999, 0)]).status_code == 422


def test_another_student_cannot_save_to_my_attempt(client, auth, world):
    data = start(client, auth, world.student, world).json()
    assert save(client, auth, world.outsider, data["attempt_id"], [(world.questions[0].id, 0)]).status_code == 404


def test_save_after_the_deadline_is_refused_and_scored(client, db, auth, world):
    attempt_id = start(client, auth, world.student, world).json()["attempt_id"]
    db.execute(update(Attempt).where(Attempt.id == attempt_id)
               .values(deadline_at=datetime.now(timezone.utc) - timedelta(seconds=1)))
    db.commit()

    response = save(client, auth, world.student, attempt_id, [(world.questions[0].id, 0)])
    assert response.status_code == 409
    status = db.scalar(select(Attempt.status).where(Attempt.id == attempt_id))
    assert status == "submitted"


def test_submit_scores_only_correct_answers(client, auth, world):
    data = start(client, auth, world.student, world).json()
    attempt_id = data["attempt_id"]
    by_id = {q.id: q for q in world.questions}
    pairs = [(shown["question_id"], shown_position(attempt_id, by_id[shown["question_id"]], correct=i < 3))
             for i, shown in enumerate(data["questions"])]
    save(client, auth, world.student, attempt_id, pairs)

    response = client.post(f"/attempts/{attempt_id}/submit", headers=auth(world.student.id))
    assert response.status_code == 200
    assert response.json()["score"] == 3
    assert response.json()["total"] == 5


def test_second_submit_returns_the_same_result_and_scores_once(client, db, auth, world):
    attempt_id = start(client, auth, world.student, world).json()["attempt_id"]
    first = client.post(f"/attempts/{attempt_id}/submit", headers=auth(world.student.id)).json()
    second = client.post(f"/attempts/{attempt_id}/submit", headers=auth(world.student.id)).json()
    assert first == second
    count = db.scalar(select(func.count()).select_from(Event).where(
        Event.name == "test_submitted", Event.props["attempt_id"].as_integer() == attempt_id))
    assert count == 1


def test_review_is_hidden_until_submitted(client, auth, world):
    attempt_id = start(client, auth, world.student, world).json()["attempt_id"]
    response = client.get(f"/attempts/{attempt_id}/review", headers=auth(world.student.id))
    assert response.status_code == 409


def test_review_after_submit_shows_correct_answers(client, auth, world):
    attempt_id = start(client, auth, world.student, world).json()["attempt_id"]
    client.post(f"/attempts/{attempt_id}/submit", headers=auth(world.student.id))
    review = client.get(f"/attempts/{attempt_id}/review", headers=auth(world.student.id)).json()
    by_id = {q.id: q for q in world.questions}
    assert review["total"] == 5
    for item in review["items"]:
        question = by_id[item["question_id"]]
        assert item["correct_answer"] == question.options[question.correct_option]
        assert item["explanation"] == question.explanation


def test_expired_attempt_is_scored_from_saved_answers(client, db, auth, world):
    data = start(client, auth, world.student, world).json()
    attempt_id = data["attempt_id"]
    by_id = {q.id: q for q in world.questions}
    first_two = data["questions"][:2]
    save(client, auth, world.student, attempt_id,
         [(shown["question_id"], shown_position(attempt_id, by_id[shown["question_id"]], correct=True))
          for shown in first_two])

    deadline = datetime.now(timezone.utc) - timedelta(seconds=1)
    db.execute(update(Attempt).where(Attempt.id == attempt_id).values(deadline_at=deadline))
    db.commit()

    review = client.get(f"/attempts/{attempt_id}/review", headers=auth(world.student.id))
    assert review.status_code == 200
    assert review.json()["score"] == 2
    attempt = db.scalar(select(Attempt).where(Attempt.id == attempt_id))
    assert attempt.status == "submitted"
    assert attempt.submitted_at == attempt.deadline_at