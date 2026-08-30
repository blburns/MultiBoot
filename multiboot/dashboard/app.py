"""FastAPI application factory."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from multiboot.dashboard.api import router as api_router
from multiboot.dashboard.views import router as views_router
from multiboot.store import ConfigStore

_DASHBOARD_DIR = Path(__file__).resolve().parent


class TokenAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        token = os.environ.get("MULTIBOOT_TOKEN")
        if token and request.url.path.startswith("/api/"):
            header = request.headers.get("X-Multiboot-Token")
            if header != token:
                return JSONResponse(status_code=401, content={"detail": "invalid token"})
        return await call_next(request)


def create_app(store: ConfigStore | None = None) -> FastAPI:
    if store is None:
        store = ConfigStore.from_env()

    app = FastAPI(title="MultiBoot", version="0.1.0")
    app.state.store = store
    app.add_middleware(TokenAuthMiddleware)
    app.include_router(api_router, prefix="/api/v1")
    app.include_router(views_router)

    static_dir = _DASHBOARD_DIR / "static"
    if static_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    return app
