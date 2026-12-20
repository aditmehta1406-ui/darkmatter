"""Interactive CLI to securely reset the existing 'admin' account password."""

from getpass import getpass
import sys
from typing import Callable

from sqlalchemy.orm import Session

from app.auth import hash_password, validate_password_strength, verify_password
from app.database import SessionLocal
from app.models import (
    Activity,
    Approval,
    AuditLog,
    Case,
    Endpoint,
    Policy,
    UserAccount,
    Vendor,
)
from app.seed_loader import log_audit


def reset_existing_admin_password(
    db: Session,
    prompt_fn: Callable[[str], str] = getpass,
) -> tuple[bool, str]:
    """Prompt with hidden input, hash via auth.hash_password(), update only 'admin' in a transaction, and verify."""
    admin_user = db.query(UserAccount).filter(UserAccount.username == "admin").first()
    if admin_user is None:
        return False, "Error: existing 'admin' account not found. Refusing to create a new account or alter database."

    password = prompt_fn("New password for 'admin' (min 10 chars, hidden): ")
    confirm = prompt_fn("Confirm new password for 'admin' (hidden): ")
    if password != confirm:
        return False, "Error: passwords do not match. Database unchanged."

    try:
        validate_password_strength(password)
    except ValueError as exc:
        return False, f"Error: {exc} Database unchanged."

    new_hash = hash_password(password)
    if not verify_password(password, new_hash):
        return False, "Error: generated password hash failed verification. Database unchanged."

    try:
        admin_user.password_hash = new_hash
        db.flush()
        db.refresh(admin_user)
        if not verify_password(password, admin_user.password_hash):
            db.rollback()
            return False, "Error: stored password hash failed verification. Transaction rolled back."

        log_audit(
            db,
            who=admin_user.username,
            role=admin_user.role,
            what="cli_reset_password",
            object_type="user_account",
            object_id=admin_user.username,
            after_obj={"method": "cli_hidden_prompt"},
        )
        db.commit()
    except Exception as exc:  # pragma: no cover - defensive rollback
        db.rollback()
        return False, f"Error updating password ({type(exc).__name__}). Transaction rolled back."
    finally:
        password = ""
        confirm = ""

    counts = {
        "user_accounts": db.query(UserAccount).count(),
        "activities": db.query(Activity).count(),
        "policies": db.query(Policy).count(),
        "vendors": db.query(Vendor).count(),
        "approvals": db.query(Approval).count(),
        "cases": db.query(Case).count(),
        "audit_logs": db.query(AuditLog).count(),
        "endpoints": db.query(Endpoint).count(),
    }
    return True, (
        "Admin password reset and verified successfully.\n"
        f"Preserved database counts: {counts}"
    )


def main() -> int:
    db = SessionLocal()
    try:
        ok, message = reset_existing_admin_password(db, prompt_fn=getpass)
        print(message)
        return 0 if ok else 1
    except (KeyboardInterrupt, EOFError):
        db.rollback()
        print("\nPassword reset cancelled. Database unchanged.")
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
