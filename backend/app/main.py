from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

from app.api.analytics import router as analytics_router
from app.api.auth import router as auth_router
from app.api.dashboard import router as dashboard_router
from app.api.errors import router as errors_router
from app.api.goals import router as goals_router
from app.api.grammar import router as grammar_router
from app.api.health import router as health_router
from app.api.import_export import router as import_export_router
from app.api.meanings import router as meanings_router
from app.api.references import router as references_router
from app.api.sources import router as sources_router
from app.api.srs import router as srs_router
from app.api.tags import router as tags_router
from app.api.vocabularies import router as vocabularies_router
from app.core.config import get_settings

FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(title=settings.app_name, version="0.2.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def no_stale_frontend_cache(request: Request, call_next) -> Response:
        response = await call_next(request)
        path = request.url.path
        if path == "/" or path == "/service-worker.js" or path.startswith("/js/") or path.startswith("/css/"):
            response.headers["Cache-Control"] = "no-cache, must-revalidate"
        return response

    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(dashboard_router)
    app.include_router(goals_router)
    app.include_router(srs_router)
    app.include_router(grammar_router)
    app.include_router(errors_router)
    app.include_router(analytics_router)
    app.include_router(import_export_router)
    app.include_router(references_router)
    app.include_router(tags_router)
    app.include_router(sources_router)
    app.include_router(meanings_router)
    app.include_router(vocabularies_router)

    if FRONTEND_DIR.exists():
        app.mount("/css", StaticFiles(directory=FRONTEND_DIR / "css"), name="css")
        app.mount("/js", StaticFiles(directory=FRONTEND_DIR / "js"), name="js")
        app.mount("/assets", StaticFiles(directory=FRONTEND_DIR / "assets"), name="assets")

        @app.get("/", include_in_schema=False)
        def serve_index() -> FileResponse:
            return FileResponse(FRONTEND_DIR / "index.html")

        @app.get("/manifest.json", include_in_schema=False)
        def serve_manifest() -> FileResponse:
            return FileResponse(FRONTEND_DIR / "manifest.json")

        @app.get("/service-worker.js", include_in_schema=False)
        def serve_service_worker() -> FileResponse:
            return FileResponse(FRONTEND_DIR / "service-worker.js")

    return app


app = create_app()
