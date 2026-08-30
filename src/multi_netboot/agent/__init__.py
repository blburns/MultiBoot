"""Site agent: expose status, pull/apply generated trees, optionally supervise daemons."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse

from multi_netboot import __version__
from multi_netboot.audit import log_event
from multi_netboot.daemons.supervisor import ControlGated, Supervisor, control_allowed
from multi_netboot.paths import repo_root
from multi_netboot.render import render_site
from multi_netboot.site import SiteConfig

TOKEN_ENV = "MULTI_NETBOOT_TOKEN"


def runtime_dir(site_id: str) -> Path:
    return repo_root() / "var" / "sites" / site_id


def _check_token(header: str | None) -> None:
    expected = os.environ.get(TOKEN_ENV)
    if not expected:
        return
    if header != expected:
        raise HTTPException(status_code=401, detail="invalid token")


def create_agent(site: SiteConfig) -> FastAPI:
    app = FastAPI(title=f"Multi-Netboot agent ({site.id})", version=__version__)
    app.state.site = site
    app.state.supervisor = Supervisor(site, runtime_dir(site.id))

    @app.get("/health")
    def health() -> dict:
        return {
            "ok": True,
            "site": site.id,
            "topology": site.topology,
            "version": __version__,
        }

    @app.get("/status")
    def status(x_multi_netboot_token: str | None = Header(default=None)) -> dict:
        _check_token(x_multi_netboot_token)
        sup: Supervisor = app.state.supervisor
        procs = [p.__dict__ for p in sup.status()]
        return {
            "site": site.id,
            "topology": site.topology,
            "control_allowed": control_allowed(),
            "processes": procs,
        }

    @app.post("/apply")
    def apply(x_multi_netboot_token: str | None = Header(default=None)) -> JSONResponse:
        _check_token(x_multi_netboot_token)
        dest = runtime_dir(site.id)
        written = render_site(site, dest, who="agent")
        log_event("apply", who="agent", site=site.id, detail={"files": len(written)})
        restarted = False
        note = "rendered; daemons not restarted (explicit control off)"
        if control_allowed():
            try:
                app.state.supervisor.runtime = dest
                app.state.supervisor.reload()
                restarted = True
                note = "rendered and daemons reloaded"
            except ControlGated as exc:
                note = str(exc)
        return JSONResponse(
            {
                "ok": True,
                "site": site.id,
                "rendered": {k: str(v) for k, v in written.items()},
                "restarted": restarted,
                "note": note,
            }
        )

    return app
