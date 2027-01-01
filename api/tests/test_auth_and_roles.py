from sqlalchemy import select, update

from app.db.models import User


def question_body():
    return {"topic": "Arrays", "difficulty": "easy", "stem": "Which is faster?",
            "options": ["A", "B"], "correct_option": 0, "explanation": "Because."}


def fake_google(email="new@gmail.com", sub="google-123", verified=True):
    def verify(token):
        return {"sub": sub, "email": email, "email_verified": verified, "name": "New Student"}
    return verify


def test_first_sign_in_creates_a_student(client, db, monkeypatch):
    monkeypatch.setattr("app.routers.auth.verify_google_token", fake_google())
    response = client.post("/auth/google", json={"id_token": "anything"})
    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    user = db.scalar(select(User).where(User.google_sub == "google-123"))
    assert user.role == "student"
    assert user.batch_id is None


def test_unverified_email_is_refused(client, monkeypatch):
    monkeypatch.setattr("app.routers.auth.verify_google_token", fake_google(verified=False))
    assert client.post("/auth/google", json={"id_token": "x"}).status_code == 401


def test_invalid_google_token_is_refused(client, monkeypatch):
    def reject(token):
        raise ValueError("bad token")
    monkeypatch.setattr("app.routers.auth.verify_google_token", reject)
    assert client.post("/auth/google", json={"id_token": "x"}).status_code == 401


def test_me_needs_a_token(client):
    assert client.get("/me").status_code == 401


def test_me_returns_profile_without_google_id(client, world, auth):
    response = client.get("/me", headers=auth(world.student.id))
    assert response.status_code == 200
    assert response.json()["role"] == "student"
    assert "google_sub" not in response.json()


def test_student_cannot_create_a_question(client, world, auth):
    response = client.post("/questions", json=question_body(), headers=auth(world.student.id))
    assert response.status_code == 403


def test_trainer_can_create_a_question(client, world, auth):
    response = client.post("/questions", json=question_body(), headers=auth(world.trainer.id))
    assert response.status_code == 201


def test_role_change_applies_on_the_next_request(client, db, world, auth):
    headers = auth(world.student.id)
    assert client.get("/questions", headers=headers).status_code == 403
    db.execute(update(User).where(User.id == world.student.id).values(role="trainer"))
    db.commit()
    assert client.get("/questions", headers=headers).status_code == 200