from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.auth import (
    BootstrapConflictError,
    bootstrap_initial_admin,
    create_access_token,
    get_current_user,
    has_admin_account,
    hash_password,
    require_roles,
    validate_password_strength,
    verify_password,
)
from app.database import get_db
from app.models import UserAccount
from app.schemas import (
    BootstrapAdminRequest,
    LoginRequest,
    TokenResponse,
    UserCreateRequest,
    UserPasswordResetRequest,
    UserUpdateRequest,
)
from app.seed_loader import log_audit

router = APIRouter(prefix="/api/auth", tags=["Authentication & RBAC"])


@router.get("/bootstrap-status")
def bootstrap_status(db: Session = Depends(get_db)):
    """Report whether an initial administrator exists (exposes no credentials)."""
    return {"admin_exists": has_admin_account(db)}


@router.post("/bootstrap-admin", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def bootstrap_admin_endpoint(req: BootstrapAdminRequest, db: Session = Depends(get_db)):
    """One-time initial administrator creation when no administrator exists."""
    if has_admin_account(db):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Initial administrator already exists; bootstrap is disabled.",
        )
    try:
        admin = bootstrap_initial_admin(
            db,
            username=req.username,
            password=req.password,
            display_name=req.display_name,
        )
    except BootstrapConflictError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    log_audit(
        db,
        who=admin.username,
        role=admin.role,
        what="bootstrap_admin",
        object_type="user_account",
        object_id=admin.username,
    )
    db.commit()
    token = create_access_token(admin)
    return TokenResponse(
        access_token=token,
        username=admin.username,
        display_name=admin.display_name,
        role=admin.role,
    )


@router.post("/login", response_model=TokenResponse)
def login(req: LoginRequest, db: Session = Depends(get_db)):
    clean_username = (req.username or "").strip()
    user = db.query(UserAccount).filter(UserAccount.username == clean_username, UserAccount.active.is_(True)).first()
    if not user or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid username or password")
    token = create_access_token(user)
    log_audit(db, who=user.username, role=user.role, what="login", object_type="user_account", object_id=user.username)
    db.commit()
    return TokenResponse(
        access_token=token,
        username=user.username,
        display_name=user.display_name,
        role=user.role,
    )


@router.post("/logout")
def logout(user: UserAccount = Depends(get_current_user), db: Session = Depends(get_db)):
    """Record explicit logout in the audit log (client discards bearer token)."""
    log_audit(db, who=user.username, role=user.role, what="logout", object_type="user_account", object_id=user.username)
    db.commit()
    return {"status": "logged_out", "username": user.username}


@router.get("/me")
def me(user: UserAccount = Depends(get_current_user)):
    return {
        "username": user.username,
        "display_name": user.display_name,
        "role": user.role,
        "department_id": user.department_id,
    }


@router.get("/users")
def list_users(
    admin: UserAccount = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    users = db.query(UserAccount).order_by(UserAccount.username.asc()).all()
    return [
        {
            "username": u.username,
            "display_name": u.display_name,
            "role": u.role,
            "department_id": u.department_id,
            "active": u.active,
        }
        for u in users
    ]


@router.post("/users", status_code=status.HTTP_201_CREATED)
def create_user(
    req: UserCreateRequest,
    admin: UserAccount = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    """Create an additional user account (Administrator only; never returns passwords)."""
    clean_username = req.username.strip()
    if not clean_username or any(ch.isspace() for ch in clean_username):
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Invalid username.")
    if db.query(UserAccount).filter(UserAccount.username == clean_username).first() is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Username already exists.")

    try:
        validate_password_strength(req.password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    new_user = UserAccount(
        username=clean_username,
        display_name=req.display_name.strip(),
        role=req.role,
        password_hash=hash_password(req.password),
        department_id=req.department_id,
        active=True,
    )
    db.add(new_user)
    log_audit(
        db,
        who=admin.username,
        role=admin.role,
        what="create_user",
        object_type="user_account",
        object_id=clean_username,
        after_obj={"username": clean_username, "role": req.role, "department_id": req.department_id},
    )
    db.commit()
    return {
        "username": new_user.username,
        "display_name": new_user.display_name,
        "role": new_user.role,
        "department_id": new_user.department_id,
        "active": new_user.active,
    }


@router.patch("/users/{target_username}")
def update_user(
    target_username: str,
    req: UserUpdateRequest,
    admin: UserAccount = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    """Update user role, display name, or active status (Administrator only)."""
    target = db.query(UserAccount).filter(UserAccount.username == target_username).first()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    before = {"role": target.role, "active": target.active, "display_name": target.display_name}

    if req.role is not None:
        if target.username == admin.username and req.role != "admin":
            other_admins = (
                db.query(UserAccount)
                .filter(UserAccount.role == "admin", UserAccount.active.is_(True), UserAccount.username != admin.username)
                .count()
            )
            if other_admins == 0:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="Cannot change role of your own account when no other active administrator exists.",
                )
        target.role = req.role
    if req.active is not None:
        if target.username == admin.username and req.active is False:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot deactivate your own admin account.")
        target.active = req.active
    if req.display_name is not None:
        target.display_name = req.display_name.strip()

    log_audit(
        db,
        who=admin.username,
        role=admin.role,
        what="update_user",
        object_type="user_account",
        object_id=target.username,
        before_obj=before,
        after_obj={"role": target.role, "active": target.active, "display_name": target.display_name},
    )
    db.commit()
    return {
        "username": target.username,
        "display_name": target.display_name,
        "role": target.role,
        "department_id": target.department_id,
        "active": target.active,
    }


@router.post("/users/{target_username}/reset-password")
def reset_user_password(
    target_username: str,
    req: UserPasswordResetRequest,
    admin: UserAccount = Depends(require_roles(["admin"])),
    db: Session = Depends(get_db),
):
    """Securely reset a user's password (Administrator only; hashes immediately and never logs plaintext)."""
    target = db.query(UserAccount).filter(UserAccount.username == target_username).first()
    if not target:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found.")

    try:
        validate_password_strength(req.new_password)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    target.password_hash = hash_password(req.new_password)
    log_audit(
        db,
        who=admin.username,
        role=admin.role,
        what="reset_password",
        object_type="user_account",
        object_id=target.username,
        after_obj={"password_reset_by": admin.username},
    )
    db.commit()
    return {"status": "password_reset", "username": target.username}
