import getpass
import secrets
import sys
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

from backend.auth import hash_password
from backend.db import AppUser, Session, initialize_database


def create_user(generate_credentials: bool = False) -> int:
    initialize_database()
    if generate_credentials:
        username = "leadpilot-admin"
        with Session() as session:
            while session.query(AppUser.id).filter_by(username=username).first():
                username = f"leadpilot-admin-{secrets.token_hex(3)}"
            password = secrets.token_urlsafe(24)
        confirmation = password
    else:
        username = input("Username: ").strip().lower()
        password = ""
        confirmation = ""

    if len(username) < 3 or len(username) > 120:
        print("Username must contain between 3 and 120 characters.")
        return 1

    if not generate_credentials:
        password = getpass.getpass("Password (minimum 12 characters): ")
        confirmation = getpass.getpass("Confirm password: ")
    if password != confirmation:
        print("Passwords do not match.")
        return 1

    try:
        password_hash = hash_password(password)
    except ValueError as exc:
        print(str(exc))
        return 1

    with Session() as session:
        if session.query(AppUser).filter_by(username=username).first():
            print("That username already exists.")
            return 1
        session.add(AppUser(username=username, password_hash=password_hash))
        session.commit()

    if generate_credentials:
        print("Application user created. Save this password now; it cannot be retrieved later.")
        print(f"Username: {username}")
        print(f"Password: {password}")
    else:
        print("Application user created.")
    return 0


def main() -> int:
    if len(sys.argv) == 2 and sys.argv[1] == "create-user":
        return create_user()
    if len(sys.argv) == 3 and sys.argv[1:] == ["create-user", "--generate"]:
        return create_user(generate_credentials=True)
    if len(sys.argv) != 2 or sys.argv[1] != "create-user":
        print("Usage: python -m backend.auth_cli create-user [--generate]")
        return 2
    return create_user()


if __name__ == "__main__":
    raise SystemExit(main())
