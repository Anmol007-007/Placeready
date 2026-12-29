import argparse
import sys

from sqlalchemy import func, select

from app.db.models import User
from app.db.session import SessionLocal

ALLOWED_ROLES = ("student", "trainer", "admin")


def set_role(email: str, role: str) -> int:
    with SessionLocal() as db:
        users = db.scalars(
            select(User).where(func.lower(User.email) == email.strip().lower())
        ).all()

        if len(users) == 0:
            print(f"No user with email {email}. Sign in once with that Google account first.")
            return 1
        if len(users) > 1:
            print(f"More than one user has the email {email}. Fix this in the database by hand.")
            return 1

        user = users[0]
        old_role = user.role
        user.role = role
        db.commit()
        print(f"{user.name} ({user.email}): {old_role} -> {role}")
        return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="PlaceReady administration commands")
    commands = parser.add_subparsers(dest="command", required=True)

    role_cmd = commands.add_parser("set-role", help="Change a user's role")
    role_cmd.add_argument("--email", required=True)
    role_cmd.add_argument("--role", required=True, choices=ALLOWED_ROLES)

    args = parser.parse_args()
    sys.exit(set_role(args.email, args.role))


if __name__ == "__main__":
    main()