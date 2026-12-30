from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from backend.config import BASE_DIR, UPLOADS_DIR, settings
from backend.database import Base, SessionLocal, engine, run_lightweight_migrations
from backend.routers import admin, auth, events, finance, licenses, members, messaging, registry
from backend.seed import seed_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    run_lightweight_migrations()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description="Application Web & PWA de gestion fédérale, licences, compétitions WDSF et trésorerie pour la FECODAS (RDC).",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# API Routers
app.include_router(auth.router)
app.include_router(members.router)
app.include_router(licenses.router)
app.include_router(events.router)
app.include_router(finance.router)
app.include_router(messaging.router)
app.include_router(registry.router)
app.include_router(admin.router)

# Serve uploaded non-sensitive public files (profile photos & payment proofs)
app.mount("/api/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")

FRONTEND_DIR = BASE_DIR / "frontend"
if FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="frontend_static")


NO_CACHE_HEADERS = {
    "Cache-Control": "no-cache, no-store, must-revalidate",
    "Pragma": "no-cache",
    "Expires": "0",
}


@app.get("/api/health")
def health_check():
    return {"status": "ok", "app": settings.APP_NAME, "version": "1.24.0"}


@app.get("/manifest.json")
def pwa_manifest():
    return FileResponse(str(FRONTEND_DIR / "manifest.json"), media_type="application/manifest+json", headers=NO_CACHE_HEADERS)


@app.get("/sw.js")
def pwa_service_worker():
    return FileResponse(str(FRONTEND_DIR / "sw.js"), media_type="application/javascript", headers=NO_CACHE_HEADERS)


@app.get("/")
def serve_index():
    return FileResponse(str(FRONTEND_DIR / "index.html"), media_type="text/html; charset=utf-8", headers=NO_CACHE_HEADERS)
