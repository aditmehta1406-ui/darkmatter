from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.decision_engine import evaluate_all_activities
from app.graph_builder import rebuild_lineage_edges
from app.models import Decision
from app.routers import (
    activities_router,
    auth_router,
    cases_router,
    dashboard_router,
    governance_router,
    policies_router,
    reports_router,
)
from app.seed_loader import load_seed_data_if_empty


def bootstrap_database() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seeded = load_seed_data_if_empty(db)
        if seeded or db.query(Decision).count() == 0:
            evaluate_all_activities(db)
            rebuild_lineage_edges(db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app: FastAPI):
    bootstrap_database()
    yield


app = FastAPI(
    title=settings.app_name,
    description=(
        "Academic Data Leakage & Governance Intelligence Prototype. "
        "LAB / FICTIONAL DATA ONLY. Evaluates 100 fictional activities with "
        "context-aware rules, six-question explanations, RBAC, and audit logging."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(auth_router.router)
app.include_router(dashboard_router.router)
app.include_router(activities_router.router)
app.include_router(governance_router.router)
app.include_router(policies_router.router)
app.include_router(cases_router.router)
app.include_router(reports_router.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "banner": settings.lab_banner}
