"""Control-plane JSON API."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from multi_netboot import __version__
from multi_netboot.agent import runtime_dir
from multi_netboot.assets import expected_assets, scan_http_tree
from multi_netboot.audit import log_event, recent
from multi_netboot.catalog.load import load_catalogs
from multi_netboot.control.fleet import probe_site
from multi_netboot.daemons.supervisor import ControlGated, Supervisor, control_allowed
from multi_netboot.menu.compile import compile_menus
from multi_netboot.mirrors import load_mirror_catalog
from multi_netboot.profiles import load_profile_defs, render_site_unattended
from multi_netboot.render import render_site
from multi_netboot.site import list_sites, load_secrets, load_site, save_site

router = APIRouter()


class ProfileVarsBody(BaseModel):
    vars: dict = Field(default_factory=dict)


class ApplyBody(BaseModel):
    restart: bool = False


@router.get("/health")
def health() -> dict:
    return {"ok": True, "version": __version__, "name": "Multi-Netboot"}


@router.get("/catalog")
def catalog() -> dict:
    catalogs = load_catalogs()
    return {
        "vendors": [
            {
                "vendor": c.vendor,
                "label": c.label,
                "family": c.family,
                "mirror_key": c.mirror_key,
                "releases": [
                    {
                        "id": r.id,
                        "version": r.version,
                        "label": r.label,
                        "arches": r.arches,
                        "variants": [v.model_dump() for v in r.variants],
                    }
                    for r in c.releases
                ],
            }
            for c in catalogs
        ]
    }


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
    compiled = compile_menus(site)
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
            Supervisor(site, dest).reload()
            restarted = True
            note = "rendered and daemons reloaded"
        except ControlGated as exc:
            raise HTTPException(403, str(exc)) from exc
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


@router.get("/fleet")
def fleet() -> dict:
    return {"sites": [probe_site(s) for s in list_sites()]}


@router.get("/audit")
def audit(limit: int = 50) -> dict:
    return {"events": recent(limit)}


def _site(site_id: str):
    try:
        return load_site(site_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
