import argparse
import sys

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Batch, User
from app.db.session import SessionLocal

ALLOWED_ROLES = ("student", "trainer", "admin")


def find_user(db: Session, email: str) -> User | None:
    # Returns the one user with this email, or None after printing why.
    users = db.scalars(
        select(User).where(func.lower(User.email) == email.strip().lower())
    ).all()

    if len(users) == 0:
        print(f"No user with email {email}. Sign in once with that Google account first.")
        return None
    if len(users) > 1:
        print(f"More than one user has the email {email}. Fix this in the database by hand.")
        return None
    return users[0]


def set_role(email: str, role: str) -> int:
    with SessionLocal() as db:
        user = find_user(db, email)
        if user is None:
            return 1
        old_role = user.role
        user.role = role
        db.commit()
        print(f"{user.name} ({user.email}): {old_role} -> {role}")
        return 0


def set_batch(email: str, batch_id: int) -> int:
    with SessionLocal() as db:
        user = find_user(db, email)
        if user is None:
            return 1
        batch = db.get(Batch, batch_id)
        if batch is None:
            print(f"No batch with id {batch_id}.")
            return 1
        user.batch_id = batch.id
        db.commit()
        print(f"{user.name} ({user.email}) is now in batch {batch.name}")
        return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="PlaceReady administration commands")
    commands = parser.add_subparsers(dest="command", required=True)

    role_cmd = commands.add_parser("set-role", help="Change a user's role")
    role_cmd.add_argument("--email", required=True)
    role_cmd.add_argument("--role", required=True, choices=ALLOWED_ROLES)

    batch_cmd = commands.add_parser("set-batch", help="Put a user in a batch")
    batch_cmd.add_argument("--email", required=True)
    batch_cmd.add_argument("--batch-id", required=True, type=int)

    args = parser.parse_args()
    if args.command == "set-role":
        sys.exit(set_role(args.email, args.role))
    sys.exit(set_batch(args.email, args.batch_id))


if __name__ == "__main__":
    main()