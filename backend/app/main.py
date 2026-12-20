from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import SessionLocal, engine
from app.decision_engine import evaluate_all_activities
from app.graph_builder import rebuild_lineage_edges
from app.migrations import apply_schema_migrations, ensure_endpoint_reference_data, ensure_gap_closure_updates
from app.models import Decision
from app.routers import (
    activities_router,
    auth_router,
    cases_router,
    dashboard_router,
    endpoints_router,
    governance_router,
    policies_router,
    reports_router,
)
from app.seed_loader import load_seed_data_if_empty


def bootstrap_database() -> None:
    apply_schema_migrations(engine)
    db = SessionLocal()
    try:
        seeded = load_seed_data_if_empty(db)
        ensure_endpoint_reference_data(db)
        upgraded = ensure_gap_closure_updates(db)
        if seeded or upgraded or db.query(Decision).count() == 0:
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
    allow_headers=["Authorization", "Content-Type", "X-Endpoint-Id", "X-Endpoint-Token"],
)

app.include_router(auth_router.router)
app.include_router(endpoints_router.router)
app.include_router(dashboard_router.router)
app.include_router(activities_router.router)
app.include_router(governance_router.router)
app.include_router(policies_router.router)
app.include_router(cases_router.router)
app.include_router(reports_router.router)


@app.get("/api/health")
def health():
    return {"status": "ok", "banner": settings.lab_banner}


FRONTEND_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if (FRONTEND_DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST / "assets")), name="assets")


@app.get("/", include_in_schema=False)
def serve_spa_root():
    index_file = FRONTEND_DIST / "index.html"
    if index_file.is_file():
        return FileResponse(str(index_file))
    return {"status": "ok", "message": "DARKMATTER API running. Build frontend/dist or run Vite dev server."}
