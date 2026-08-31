"""Site agent: expose status, pull/apply generated trees, optionally supervise daemons."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from multi_netboot import __version__
from multi_netboot.audit import log_event
from multi_netboot.daemons.supervisor import ControlGated, Supervisor, control_allowed
from multi_netboot.machines import (
    complete_machine,
    enlist_machine,
    fail_machine,
    find_by_mac,
    get_machine,
    load_machines,
    save_machines,
)
from multi_netboot.paths import repo_root
from multi_netboot.render import render_site
from multi_netboot.site import SiteConfig

TOKEN_ENV = "MULTI_NETBOOT_TOKEN"


class EnlistIn(BaseModel):
    mac: str
    hostname: str | None = None
    id: str | None = None
    arch: str = "amd64"
    ipv4: str | None = None
    ready: bool = True


class CallbackIn(BaseModel):
    event: str
    machine_id: str | None = None
    mac: str | None = None


class ApplyIn(BaseModel):
    restart: bool = False


class DaemonActionIn(BaseModel):
    names: list[str] = Field(default_factory=list)
    dry_run: bool = False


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
    def apply(
        body: ApplyIn | None = None,
        x_multi_netboot_token: str | None = Header(default=None),
    ) -> JSONResponse:
        _check_token(x_multi_netboot_token)
        dest = runtime_dir(site.id)
        written = render_site(site, dest, who="agent")
        log_event("apply", who="agent", site=site.id, detail={"files": len(written)})
        restarted = False
        note = "rendered; daemons not restarted"
        restart = bool(body and body.restart)
        if restart:
            if not control_allowed():
                raise HTTPException(
                    status_code=403,
                    detail="set MULTI_NETBOOT_ALLOW_CONTROL=1 to restart daemons on apply",
                )
            try:
                app.state.supervisor.runtime = dest
                app.state.supervisor.reload()
                restarted = True
                note = "rendered and daemons reloaded"
            except ControlGated as exc:
                raise HTTPException(status_code=403, detail=str(exc)) from exc
        return JSONResponse(
            {
                "ok": True,
                "site": site.id,
                "rendered": {k: str(v) for k, v in written.items()},
                "restarted": restarted,
                "note": note,
            }
        )

    def _daemon_result(states) -> dict:
        return {
            "ok": True,
            "site": site.id,
            "control_allowed": control_allowed(),
            "processes": [p.__dict__ for p in states],
        }

    @app.get("/daemons")
    def daemons_status(x_multi_netboot_token: str | None = Header(default=None)) -> dict:
        _check_token(x_multi_netboot_token)
        app.state.supervisor.runtime = runtime_dir(site.id)
        return _daemon_result(app.state.supervisor.status())

    @app.post("/daemons/start")
    def daemons_start(
        body: DaemonActionIn | None = None,
        x_multi_netboot_token: str | None = Header(default=None),
    ) -> dict:
        return _daemon_action("start", body, x_multi_netboot_token)

    @app.post("/daemons/stop")
    def daemons_stop(
        body: DaemonActionIn | None = None,
        x_multi_netboot_token: str | None = Header(default=None),
    ) -> dict:
        return _daemon_action("stop", body, x_multi_netboot_token)

    @app.post("/daemons/reload")
    def daemons_reload(
        body: DaemonActionIn | None = None,
        x_multi_netboot_token: str | None = Header(default=None),
    ) -> dict:
        return _daemon_action("reload", body, x_multi_netboot_token)

    def _daemon_action(
        action: str,
        body: DaemonActionIn | None,
        token: str | None,
    ) -> dict:
        _check_token(token)
        names = list(body.names) if body and body.names else None
        dry_run = bool(body and body.dry_run)
        sup: Supervisor = app.state.supervisor
        sup.runtime = runtime_dir(site.id)
        try:
            if action == "start":
                states = sup.start(names, dry_run=dry_run)
            elif action == "stop":
                states = sup.stop(names, dry_run=dry_run)
            else:
                states = sup.reload(names, dry_run=dry_run)
        except ControlGated as exc:
            raise HTTPException(status_code=403, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        log_event(
            f"daemons-{action}",
            who="agent",
            site=site.id,
            detail={"names": names, "dry_run": dry_run},
        )
        return _daemon_result(states)

    @app.post("/enlist")
    def enlist(
        body: EnlistIn,
        x_multi_netboot_token: str | None = Header(default=None),
    ) -> dict:
        _check_token(x_multi_netboot_token)
        machines = load_machines(site.id)
        try:
            machine = enlist_machine(
                machines,
                mac=body.mac,
                hostname=body.hostname,
                machine_id=body.id,
                arch=body.arch,
                ipv4=body.ipv4,
                ready=body.ready,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        save_machines(site.id, machines)
        dest = runtime_dir(site.id)
        render_site(site, dest, who="agent")
        log_event("enlist", who="agent", site=site.id, detail={"id": machine.id})
        return machine.model_dump(mode="json")

    @app.post("/callback")
    def callback(
        body: CallbackIn,
        x_multi_netboot_token: str | None = Header(default=None),
    ) -> dict:
        _check_token(x_multi_netboot_token)
        machines = load_machines(site.id)
        try:
            if body.machine_id:
                machine = get_machine(machines, body.machine_id)
            elif body.mac:
                found = find_by_mac(machines, body.mac)
                if found is None:
                    raise KeyError(f"no machine with MAC {body.mac}")
                machine = found
            else:
                raise ValueError("callback requires machine_id or mac")
            if body.event == "deployed":
                complete_machine(machine)
            elif body.event == "failed":
                fail_machine(machine)
            else:
                raise ValueError(f"unknown event '{body.event}'")
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        save_machines(site.id, machines)
        dest = runtime_dir(site.id)
        render_site(site, dest, who="agent")
        log_event("callback", who="agent", site=site.id, detail={"id": machine.id, "event": body.event})
        return machine.model_dump(mode="json")

    return app
