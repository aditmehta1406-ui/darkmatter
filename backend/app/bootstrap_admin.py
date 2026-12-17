"""One-time interactive CLI to bootstrap the initial DARKMATTER administrator."""

from getpass import getpass
import sys

from app.auth import bootstrap_initial_admin, has_admin_account
from app.config import settings
from app.database import Base, SessionLocal, engine


def main() -> int:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if has_admin_account(db):
            print("Bootstrap refused: an administrator account already exists.")
            return 1

        username = settings.initial_admin_username.strip() or input("Initial administrator username: ").strip()
        display_name = input("Display name [Workspace Administrator]: ").strip() or "Workspace Administrator"
        password = settings.initial_admin_password or getpass("Initial administrator password (min 10 chars): ")
        if not settings.initial_admin_password:
            confirm = getpass("Confirm administrator password: ")
            if password != confirm:
                print("Error: passwords do not match.")
                return 1

        admin = bootstrap_initial_admin(
            db,
            username=username,
            password=password,
            display_name=display_name,
        )
        print(f"Initial administrator '{admin.username}' created successfully.")
        return 0
    except ValueError as exc:
        print(f"Bootstrap failed: {exc}")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
