import sys

import pytest
from sqlalchemy.orm import sessionmaker

import app.cli as cli
from app.db.models import Batch, User


@pytest.fixture
def cli_on_test_db(engine, monkeypatch):
    # The admin command normally talks to your development database. Tests point it at the test database.
    monkeypatch.setattr(cli, "SessionLocal", sessionmaker(bind=engine))


def test_set_role_changes_the_role(cli_on_test_db, db, world, capsys):
    assert cli.set_role(world.student.email, "trainer") == 0
    db.expire_all()
    assert db.get(User, world.student.id).role == "trainer"
    assert "student -> trainer" in capsys.readouterr().out


def test_set_role_refuses_an_unknown_email(cli_on_test_db, world, capsys):
    assert cli.set_role("nobody@example.com", "admin") == 1
    assert "No user with email" in capsys.readouterr().out


def test_set_role_refuses_an_ambiguous_email(cli_on_test_db, db, world, capsys):
    db.add(User(google_sub="duplicate-sub", email=world.student.email, name="Duplicate", role="student"))
    db.commit()
    assert cli.set_role(world.student.email, "trainer") == 1
    assert "More than one user" in capsys.readouterr().out


def test_set_batch_moves_the_student(cli_on_test_db, db, world):
    other = Batch(name="Next batch", year=2028)
    db.add(other)
    db.commit()
    assert cli.set_batch(world.student.email, other.id) == 0
    db.expire_all()
    assert db.get(User, world.student.id).batch_id == other.id


def test_set_batch_refuses_an_unknown_batch(cli_on_test_db, world, capsys):
    assert cli.set_batch(world.student.email, 9999) == 1
    assert "No batch with id 9999" in capsys.readouterr().out


def test_main_passes_the_result_to_the_shell(cli_on_test_db, world, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["cli", "set-role", "--email", world.student.email, "--role", "admin"])
    with pytest.raises(SystemExit) as exit_info:
        cli.main()
    assert exit_info.value.code == 0