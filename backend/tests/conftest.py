from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.auth import bootstrap_initial_admin, hash_password
from app.config import settings
from app.database import Base, get_db
from app.decision_engine import evaluate_all_activities
from app.graph_builder import rebuild_lineage_edges
from app.main import app
from app.migrations import ensure_endpoint_reference_data
from app.models import UserAccount
from app.seed_loader import load_seed_data_if_empty

TEST_USERS = {
    "admin": ("Test Admin", "admin", "TestAdmin#2026!Strong", "DEPT-OPS"),
    "reviewer": ("Test Reviewer", "reviewer", "TestReviewer#2026!Strong", "DEPT-ENG"),
    "analyst": ("Test Analyst", "analyst", "TestAnalyst#2026!Strong", "DEPT-FIN"),
    "readonly": ("Test ReadOnly", "read_only", "TestReadOnly#2026!Strong", "DEPT-LEGAL"),
}


@pytest.fixture()
def test_db(tmp_path: Path):
    db_path = tmp_path / "test_darkmatter.db"
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    load_seed_data_if_empty(db, seed_dir=Path(settings.seed_dir))
    ensure_endpoint_reference_data(db)
    evaluate_all_activities(db)
    rebuild_lineage_edges(db)

    # Provision isolated test RBAC users only inside tmp_path test DB
    admin_info = TEST_USERS["admin"]
    bootstrap_initial_admin(
        db,
        username="admin",
        password=admin_info[2],
        display_name=admin_info[0],
        department_id=admin_info[3],
    )
    for uname, (dname, role, pw, dept) in TEST_USERS.items():
        if uname == "admin":
            continue
        db.add(
            UserAccount(
                username=uname,
                display_name=dname,
                role=role,
                password_hash=hash_password(pw),
                department_id=dept,
                active=True,
            )
        )
    db.commit()

    try:
        yield db
    finally:
        db.close()
        engine.dispose()


@pytest.fixture()
def client(test_db):
    def override_get_db():
        try:
            yield test_db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def empty_client(tmp_path: Path):
    """Fresh database client with seed data loaded and zero user accounts for bootstrap tests."""
    db_path = tmp_path / "empty_bootstrap_darkmatter.db"
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False}, future=True)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    load_seed_data_if_empty(db, seed_dir=Path(settings.seed_dir))

    def override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    db.close()
    engine.dispose()
