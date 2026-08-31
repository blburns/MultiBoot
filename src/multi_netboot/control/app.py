"""Control-plane FastAPI app."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from multi_netboot import __version__
from multi_netboot.control.api import router as api_router
from multi_netboot.control.editors import router as editors_router
from multi_netboot.control.views import router as views_router

_DIR = Path(__file__).resolve().parent
TOKEN_ENV = "MULTI_NETBOOT_TOKEN"


class TokenAuthMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        token = os.environ.get(TOKEN_ENV)
        if token and request.url.path.startswith("/api/"):
            header = request.headers.get("X-Multi-Netboot-Token")
            if header != token:
                return JSONResponse(status_code=401, content={"detail": "invalid token"})
        return await call_next(request)


def create_app() -> FastAPI:
    app = FastAPI(title="Multi-Netboot", version=__version__)
    app.add_middleware(TokenAuthMiddleware)
    app.include_router(api_router, prefix="/api/v1")
    app.include_router(editors_router, prefix="/api/v1")
    app.include_router(views_router)
    static_dir = _DIR / "static"
    if static_dir.is_dir():
        app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")
    return app
