"""Control-plane JSON API."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from multi_netboot import __version__
from multi_netboot.agent import runtime_dir
from multi_netboot.assets import expected_assets, fetch_assets, scan_http_tree
from multi_netboot.audit import log_event, recent
from multi_netboot.catalog.load import load_catalogs
from multi_netboot.control.fleet import daemon_action, daemon_snapshot, probe_site
from multi_netboot.daemons.supervisor import ControlGated, control_allowed
from multi_netboot.machines import (
    MachineAssignment,
    PowerConfig,
    allocate_machine,
    complete_machine,
    deploy_machine,
    enlist_machine,
    fail_machine,
    find_by_mac,
    get_machine,
    load_machines,
    release_machine,
    replace_machine,
    save_machines,
)
from multi_netboot.menu.compile import compile_menus
from multi_netboot.mirrors import load_mirror_catalog
from multi_netboot.power import power_command
from multi_netboot.profiles import load_profile_defs, render_site_unattended
from multi_netboot.render import render_site
from multi_netboot.site import list_sites, load_secrets, load_site, save_site

router = APIRouter()


class ProfileVarsBody(BaseModel):
    vars: dict = Field(default_factory=dict)


class ApplyBody(BaseModel):
    restart: bool = False


class EnlistBody(BaseModel):
    mac: str
    hostname: str | None = None
    id: str | None = None
    arch: str = "amd64"
    ipv4: str | None = None
    pool: str = "default"
    tags: list[str] = Field(default_factory=list)
    disk: str | None = None
    ready: bool = False
    power: PowerConfig | None = None


class DeployBody(BaseModel):
    vendor: str
    release: str
    arch: str = "amd64"
    variant: str
    instance: str


class MachineUpdate(BaseModel):
    hostname: str | None = None
    ipv4: str | None = None
    arch: str | None = None
    pool: str | None = None
    tags: list[str] | None = None
    disk: str | None = None
    power: PowerConfig | None = None


class PowerBody(BaseModel):
    action: str
    dry_run: bool = True


class CallbackBody(BaseModel):
    event: str
    machine_id: str | None = None
    mac: str | None = None


class FetchBody(BaseModel):
    dry_run: bool = True
    bound_only: bool = True


class DaemonActionBody(BaseModel):
    names: list[str] = Field(default_factory=list)
    dry_run: bool = False


@router.get("/health")
def health() -> dict:
    return {"ok": True, "version": __version__, "name": "Multi-Netboot"}


@router.get("/catalog")
def catalog() -> dict:
    catalogs = load_catalogs()
    return {"vendors": [c.model_dump(mode="json") for c in catalogs]}


@router.get("/mirrors")
def mirrors() -> dict:
    cat = load_mirror_catalog()
    return {k: v.model_dump() for k, v in cat.mirrors.items()}


@router.get("/profiles")
def profiles() -> dict:
    defs = load_profile_defs()
    return {k: v.model_dump() for k, v in defs.items()}


@router.get("/sites")
def sites() -> dict:
    return {"sites": [load_site(s).model_dump(mode="json") for s in list_sites()]}


@router.get("/sites/{site_id}")
def get_site(site_id: str) -> dict:
    try:
        return load_site(site_id).model_dump(mode="json")
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc


@router.get("/sites/{site_id}/menu")
def site_menu(site_id: str) -> dict:
    site = _site(site_id)
    compiled = compile_menus(site, machines=load_machines(site_id))
    return {"files": compiled.files}


@router.get("/sites/{site_id}/unattended")
def site_unattended(site_id: str) -> dict:
    site = _site(site_id)
    files = render_site_unattended(site, secrets=load_secrets(site_id))
    return {"files": files}


@router.put("/sites/{site_id}/profile-instances/{name}")
def update_profile_instance(site_id: str, name: str, body: ProfileVarsBody) -> dict:
    site = _site(site_id)
    if name not in site.profile_instances:
        raise HTTPException(404, f"unknown profile instance '{name}'")
    site.profile_instances[name].vars = body.vars
    save_site(site)
    log_event("profile-update", who="api", site=site_id, detail={"instance": name})
    return site.profile_instances[name].model_dump()


@router.get("/sites/{site_id}/assets")
def site_assets(site_id: str) -> dict:
    site = _site(site_id)
    root = runtime_dir(site_id) / "http-root" / "netboot"
    rows = scan_http_tree(site, root) if root.is_dir() else expected_assets(site)
    return {
        "root": str(root),
        "assets": [r.__dict__ | {"ready": r.ready} for r in rows],
    }


@router.post("/sites/{site_id}/assets/fetch")
def site_assets_fetch(site_id: str, body: FetchBody | None = None) -> dict:
    site = _site(site_id)
    dest = runtime_dir(site_id) / "http-root" / "netboot"
    dest.mkdir(parents=True, exist_ok=True)
    dry_run = True if body is None else body.dry_run
    bound_only = True if body is None else body.bound_only
    plans = fetch_assets(
        site, dest, dry_run=dry_run, bound_only=bound_only, machines=load_machines(site_id)
    )
    log_event(
        "assets-fetch",
        who="api",
        site=site_id,
        detail={"dry_run": dry_run, "count": len(plans)},
    )
    return {
        "ok": True,
        "dry_run": dry_run,
        "plans": [p.__dict__ for p in plans],
    }


@router.post("/sites/{site_id}/apply")
def apply_site(site_id: str, body: ApplyBody | None = None) -> dict:
    site = _site(site_id)
    dest = runtime_dir(site_id)
    written = render_site(site, dest, who="api")
    restart = bool(body and body.restart)
    restarted = False
    note = "rendered; daemons not restarted"
    if restart:
        if not control_allowed():
            raise HTTPException(
                403,
                "set MULTI_NETBOOT_ALLOW_CONTROL=1 to restart daemons on apply",
            )
        try:
            daemon_action(site_id, "reload", dry_run=False)
            restarted = True
            note = "rendered and daemons reloaded"
        except ControlGated as exc:
            raise HTTPException(403, str(exc)) from exc
        except PermissionError as exc:
            raise HTTPException(403, str(exc)) from exc
        except (ValueError, RuntimeError) as exc:
            raise HTTPException(400, str(exc)) from exc
    log_event(
        "apply",
        who="api",
        site=site_id,
        detail={"files": len(written), "restart": restart},
    )
    return {
        "ok": True,
        "site": site_id,
        "output": str(dest),
        "files": len(written),
        "restarted": restarted,
        "note": note,
    }


@router.get("/sites/{site_id}/daemons")
def site_daemons(site_id: str) -> dict:
    _site(site_id)
    return daemon_snapshot(site_id)


@router.post("/sites/{site_id}/daemons/{action}")
def site_daemons_action(site_id: str, action: str, body: DaemonActionBody | None = None) -> dict:
    _site(site_id)
    if action not in ("start", "stop", "reload"):
        raise HTTPException(404, f"unknown action '{action}'")
    names = list(body.names) if body and body.names else None
    dry_run = bool(body and body.dry_run)
    try:
        result = daemon_action(site_id, action, names=names, dry_run=dry_run)
    except ControlGated as exc:
        raise HTTPException(403, str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc
    log_event(
        f"daemons-{action}",
        who="api",
        site=site_id,
        detail={"names": names, "dry_run": dry_run},
    )
    return result


@router.get("/fleet")
def fleet() -> dict:
    return {"sites": [probe_site(s) for s in list_sites()]}


@router.get("/audit")
def audit(limit: int = 50) -> dict:
    return {"events": recent(limit)}


@router.get("/sites/{site_id}/machines")
def list_site_machines(site_id: str) -> dict:
    _site(site_id)
    return {"machines": [m.model_dump(mode="json") for m in load_machines(site_id)]}


@router.post("/sites/{site_id}/machines")
def enlist_site_machine(site_id: str, body: EnlistBody) -> dict:
    _site(site_id)
    machines = load_machines(site_id)
    try:
        machine = enlist_machine(
            machines,
            mac=body.mac,
            hostname=body.hostname,
            machine_id=body.id,
            arch=body.arch,
            ipv4=body.ipv4,
            pool=body.pool,
            tags=body.tags,
            disk=body.disk,
            ready=body.ready,
            power=body.power,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    save_machines(site_id, machines)
    written = _rerender(site_id, "enlist", {"id": machine.id, "mac": machine.mac})
    return {"machine": machine.model_dump(mode="json"), "rendered": len(written)}


@router.get("/sites/{site_id}/machines/{machine_id}")
def get_site_machine(site_id: str, machine_id: str) -> dict:
    _site(site_id)
    try:
        machine = get_machine(load_machines(site_id), machine_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    return machine.model_dump(mode="json")


@router.put("/sites/{site_id}/machines/{machine_id}")
def update_site_machine(site_id: str, machine_id: str, body: MachineUpdate) -> dict:
    _site(site_id)
    machines = load_machines(site_id)
    try:
        machine = get_machine(machines, machine_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    data = machine.model_dump()
    patch = body.model_dump(exclude_none=True)
    if "power" in patch and body.power is not None:
        patch["power"] = body.power.model_dump()
    data.update(patch)
    try:
        updated = machine.__class__.model_validate(data)
        machines = replace_machine(machines, updated)
    except (ValueError, KeyError) as exc:
        raise HTTPException(400, str(exc)) from exc
    save_machines(site_id, machines)
    _rerender(site_id, "machine-update", {"id": machine_id})
    return updated.model_dump(mode="json")


@router.post("/sites/{site_id}/machines/{machine_id}/allocate")
def allocate_site_machine(site_id: str, machine_id: str) -> dict:
    return _lifecycle(site_id, machine_id, allocate_machine, "allocate")


@router.post("/sites/{site_id}/machines/{machine_id}/deploy")
def deploy_site_machine(site_id: str, machine_id: str, body: DeployBody) -> dict:
    assignment = MachineAssignment(
        vendor=body.vendor,
        release=body.release,
        arch=body.arch,
        variant=body.variant,
        instance=body.instance,
    )
    site = _site(site_id)
    if body.instance not in site.profile_instances:
        raise HTTPException(400, f"unknown profile instance '{body.instance}'")
    return _lifecycle(site_id, machine_id, lambda m: deploy_machine(m, assignment), "deploy")


@router.post("/sites/{site_id}/machines/{machine_id}/release")
def release_site_machine(site_id: str, machine_id: str) -> dict:
    return _lifecycle(site_id, machine_id, release_machine, "release")


@router.post("/sites/{site_id}/machines/{machine_id}/complete")
def complete_site_machine(site_id: str, machine_id: str) -> dict:
    return _lifecycle(site_id, machine_id, complete_machine, "complete")


@router.post("/sites/{site_id}/machines/{machine_id}/fail")
def fail_site_machine(site_id: str, machine_id: str) -> dict:
    return _lifecycle(site_id, machine_id, fail_machine, "fail")


@router.post("/sites/{site_id}/machines/{machine_id}/power")
def power_site_machine(site_id: str, machine_id: str, body: PowerBody) -> dict:
    _site(site_id)
    try:
        machine = get_machine(load_machines(site_id), machine_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    try:
        result = power_command(
            machine,
            body.action,  # type: ignore[arg-type]
            secrets=load_secrets(site_id),
            dry_run=body.dry_run,
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    log_event(
        "power",
        who="api",
        site=site_id,
        detail={"id": machine_id, "action": body.action, "dry_run": result.get("dry_run")},
    )
    return result


@router.post("/sites/{site_id}/callback")
def site_callback(site_id: str, body: CallbackBody) -> dict:
    _site(site_id)
    machines = load_machines(site_id)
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
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    save_machines(site_id, machines)
    _rerender(site_id, "callback", {"id": machine.id, "event": body.event})
    return machine.model_dump(mode="json")


def _lifecycle(site_id: str, machine_id: str, fn, action: str) -> dict:
    _site(site_id)
    machines = load_machines(site_id)
    try:
        machine = get_machine(machines, machine_id)
        fn(machine)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    save_machines(site_id, machines)
    written = _rerender(site_id, action, {"id": machine_id, "status": machine.status})
    return {"machine": machine.model_dump(mode="json"), "rendered": len(written)}


def _rerender(site_id: str, action: str, detail: dict) -> dict:
    site = load_site(site_id)
    written = render_site(site, runtime_dir(site_id), who="api")
    log_event(action, who="api", site=site_id, detail=detail)
    return written


def _site(site_id: str):
    try:
        return load_site(site_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
