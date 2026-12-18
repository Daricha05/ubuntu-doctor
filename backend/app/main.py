"""Application FastAPI : moteur local d'Ubuntu Doctor AI (ubuntu-doctor-engine)."""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .api.routes import diagnostics, other, system
from .core.config import API_PREFIX, APP_NAME, APP_VERSION, Settings, get_settings
from .core.security import LocalSecurityMiddleware


def create_app(settings: Settings | None = None) -> FastAPI:
    s = settings or get_settings()
    app = FastAPI(
        title=f"{APP_NAME} — API locale", version=APP_VERSION,
        docs_url="/docs" if s.dev_mode else None, redoc_url=None,
        openapi_url=f"{API_PREFIX}/openapi.json" if s.dev_mode else None,
    )

    @app.get(f"{API_PREFIX}/health", tags=["meta"])
    def health() -> dict:
        return {"status": "ok", "version": APP_VERSION}

    for r in (system.router, diagnostics.router, other.history, other.reports, other.repair, other.settings):
        app.include_router(r, prefix=API_PREFIX)
    app.include_router(diagnostics.ws_router, prefix=API_PREFIX)

    # Ordre : la sécurité est interne, CORS externe (les 401/403 gardent les en-têtes CORS).
    app.add_middleware(LocalSecurityMiddleware, settings=s)
    app.add_middleware(CORSMiddleware, allow_origins=list(s.allowed_origins), allow_credentials=False,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                       allow_headers=["Authorization", "Content-Type"])
    return app
