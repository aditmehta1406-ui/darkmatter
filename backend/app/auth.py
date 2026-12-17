from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import secrets
import threading
from typing import Iterable

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import SystemSetting, UserAccount

bearer_scheme = HTTPBearer(auto_error=False)
PBKDF2_ITERATIONS = 310_000
LEGACY_ITERATIONS = 120_000
BOOTSTRAP_SETTING_KEY = "initial_admin_bootstrapped"
VALID_ROLES = {"admin", "reviewer", "analyst", "read_only"}
_BOOTSTRAP_LOCK = threading.Lock()


class BootstrapConflictError(ValueError):
    """Raised when an initial administrator already exists."""


def hash_password(password: str) -> str:
    """Hash a password with PBKDF2-HMAC-SHA256 and a random per-user salt."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify PBKDF2-HMAC-SHA256 password hashes (supports legacy 2-part hashes)."""
    parts = (stored_hash or "").split("$")
    if len(parts) == 4 and parts[0] == "pbkdf2_sha256":
        try:
            iterations = int(parts[1])
        except ValueError:
            return False
        salt, expected = parts[2], parts[3]
    elif len(parts) == 2:
        iterations = LEGACY_ITERATIONS
        salt, expected = parts[0], parts[1]
    else:
        return False

    computed = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations).hex()
    return hmac.compare_digest(computed, expected)


def validate_password_strength(password: str) -> None:
    if len(password or "") < 10:
        raise ValueError("Password must be at least 10 characters long.")


def create_access_token(user: UserAccount) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": user.username,
        "role": user.role,
        "display_name": user.display_name,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired authentication token: {exc}",
        ) from exc


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> UserAccount:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
        )
    payload = decode_token(credentials.credentials)
    username = payload.get("sub")
    user = db.query(UserAccount).filter(UserAccount.username == username, UserAccount.active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account not found or inactive")
    return user


def require_roles(allowed_roles: Iterable[str]):
    allowed = set(allowed_roles)

    def _checker(user: UserAccount = Depends(get_current_user)) -> UserAccount:
        if user.role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{user.role}' is not permitted for this action. Required: {sorted(allowed)}",
            )
        return user

    return _checker


def has_admin_account(db: Session) -> bool:
    """Return True if an administrator already exists or initial bootstrap completed."""
    admin_exists = db.query(UserAccount).filter(UserAccount.role == "admin").first() is not None
    flag = db.query(SystemSetting).filter(SystemSetting.key == BOOTSTRAP_SETTING_KEY).first()
    return admin_exists or (flag is not None and flag.value == "true")


def bootstrap_initial_admin(
    db: Session,
    username: str,
    password: str,
    display_name: str = "Workspace Administrator",
    department_id: str | None = "DEPT-OPS",
) -> UserAccount:
    """Atomically create the single initial administrator account if none exists yet."""
    clean_username = (username or "").strip()
    if len(clean_username) < 3 or any(ch.isspace() for ch in clean_username):
        raise ValueError("Administrator username must be at least 3 non-whitespace characters.")

    validate_password_strength(password)
    pw_hash = hash_password(password)

    with _BOOTSTRAP_LOCK:
        if has_admin_account(db):
            raise BootstrapConflictError("Initial administrator has already been created; bootstrap is disabled.")

        if db.query(UserAccount).filter(UserAccount.username == clean_username).first() is not None:
            raise BootstrapConflictError("Username already exists.")

        try:
            # Insert sentinel primary key first so concurrent multi-process transactions contend atomically.
            db.add(SystemSetting(key=BOOTSTRAP_SETTING_KEY, value="true", updated_by="bootstrap"))
            db.flush()

            admin = UserAccount(
                username=clean_username,
                display_name=(display_name or "Workspace Administrator").strip(),
                role="admin",
                password_hash=pw_hash,
                department_id=department_id,
                active=True,
            )
            db.add(admin)
            db.commit()
            db.refresh(admin)
            return admin
        except IntegrityError as exc:
            db.rollback()
            raise BootstrapConflictError(
                "Initial administrator has already been created; bootstrap is disabled."
            ) from exc


def maybe_bootstrap_admin_from_env(db: Session) -> bool:
    """Bootstrap initial admin from environment variables only when no admin exists."""
    env_user = settings.initial_admin_username.strip()
    env_pw = settings.initial_admin_password
    if not env_user or not env_pw:
        return False
    if has_admin_account(db):
        return False
    bootstrap_initial_admin(
        db,
        username=env_user,
        password=env_pw,
        display_name=settings.initial_admin_display_name,
    )
    return True
