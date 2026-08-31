"""Create/update/delete catalog, mirrors, profiles, and site overlays."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, ValidationError

from multi_netboot.audit import log_event
from multi_netboot.catalog import VendorCatalog
from multi_netboot.catalog.load import (
    catalog_by_vendor,
    delete_catalog,
    load_catalogs,
    save_catalog,
)
from multi_netboot.machines import save_machines
from multi_netboot.mirrors import MirrorDef, delete_mirror, put_mirror
from multi_netboot.profiles import (
    ProfileDef,
    delete_profile_def,
    load_profile_defs,
    load_profile_templates,
    save_profile_def,
)
from multi_netboot.refs import mirror_refs, profile_refs, vendor_refs
from multi_netboot.site import (
    ProfileBinding,
    ProfileInstance,
    SiteConfig,
    default_site,
    delete_site,
    list_sites,
    load_site,
    save_site,
)
from multi_netboot.yamlutil import require_id

router = APIRouter()


class CreateSiteBody(BaseModel):
    id: str
    label: str | None = None
    topology: str = "A"
    http_base_url: str = "http://192.168.50.10/netboot"
    next_server: str = "192.168.50.10"
    site: dict | None = None


class ProfileSaveBody(ProfileDef):
    templates: dict[str, str] = Field(default_factory=dict)


class InstanceCreateBody(BaseModel):
    name: str
    profile: str
    vars: dict = Field(default_factory=dict)


class BindingsBody(BaseModel):
    bindings: list[ProfileBinding]


def _http_err(exc: Exception) -> None:
    if isinstance(exc, (FileNotFoundError, KeyError)):
        raise HTTPException(404, str(exc)) from exc
    if isinstance(exc, ValidationError):
        raise HTTPException(400, exc.errors()) from exc
    raise HTTPException(400, str(exc)) from exc


@router.get("/catalog/{vendor}")
def get_vendor(vendor: str) -> dict:
    try:
        cat = catalog_by_vendor(load_catalogs(), vendor)
    except KeyError as exc:
        raise HTTPException(404, f"unknown vendor '{vendor}'") from exc
    return cat.model_dump(mode="json")


@router.post("/catalog")
def create_vendor(body: VendorCatalog) -> dict:
    existing = {c.vendor for c in load_catalogs()}
    if body.vendor in existing:
        raise HTTPException(409, f"vendor '{body.vendor}' already exists")
    try:
        save_catalog(body)
    except ValueError as exc:
        _http_err(exc)
    log_event("catalog-create", who="api", detail={"vendor": body.vendor})
    return body.model_dump(mode="json")


@router.put("/catalog/{vendor}")
def replace_vendor(vendor: str, body: VendorCatalog) -> dict:
    if body.vendor != vendor:
        raise HTTPException(400, "body.vendor must match the URL")
    try:
        save_catalog(body)
    except ValueError as exc:
        _http_err(exc)
    log_event("catalog-update", who="api", detail={"vendor": vendor})
    return body.model_dump(mode="json")


@router.delete("/catalog/{vendor}")
def remove_vendor(vendor: str) -> dict:
    hits = vendor_refs(vendor)
    if hits:
        raise HTTPException(409, f"vendor '{vendor}' is in use: {', '.join(hits)}")
    try:
        delete_catalog(vendor)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    log_event("catalog-delete", who="api", detail={"vendor": vendor})
    return {"ok": True, "vendor": vendor}


@router.put("/mirrors/{mirror_id}")
def replace_mirror(mirror_id: str, body: MirrorDef) -> dict:
    try:
        put_mirror(mirror_id, body)
    except ValueError as exc:
        _http_err(exc)
    log_event("mirror-update", who="api", detail={"id": mirror_id})
    return {"id": mirror_id, **body.model_dump(mode="json")}


@router.delete("/mirrors/{mirror_id}")
def remove_mirror(mirror_id: str) -> dict:
    hits = mirror_refs(mirror_id)
    if hits:
        raise HTTPException(409, f"mirror '{mirror_id}' is in use: {', '.join(hits)}")
    try:
        delete_mirror(mirror_id)
    except KeyError as exc:
        raise HTTPException(404, str(exc)) from exc
    log_event("mirror-delete", who="api", detail={"id": mirror_id})
    return {"ok": True, "id": mirror_id}


@router.get("/profiles/{profile_id}")
def get_profile(profile_id: str) -> dict:
    defs = load_profile_defs()
    if profile_id not in defs:
        raise HTTPException(404, f"unknown profile '{profile_id}'")
    pdef = defs[profile_id]
    data = pdef.model_dump(mode="json")
    data["templates"] = load_profile_templates(pdef)
    return data


@router.post("/profiles")
def create_profile(body: ProfileSaveBody) -> dict:
    if body.id in load_profile_defs():
        raise HTTPException(409, f"profile '{body.id}' already exists")
    pdef = ProfileDef.model_validate(body.model_dump(exclude={"templates"}))
    try:
        save_profile_def(pdef, templates=body.templates)
    except ValueError as exc:
        _http_err(exc)
    log_event("profile-create", who="api", detail={"id": body.id})
    return get_profile(body.id)


@router.put("/profiles/{profile_id}")
def replace_profile(profile_id: str, body: ProfileSaveBody) -> dict:
    if body.id != profile_id:
        raise HTTPException(400, "body.id must match the URL")
    pdef = ProfileDef.model_validate(body.model_dump(exclude={"templates"}))
    try:
        save_profile_def(pdef, templates=body.templates)
    except ValueError as exc:
        _http_err(exc)
    log_event("profile-library-update", who="api", detail={"id": profile_id})
    return get_profile(profile_id)


@router.delete("/profiles/{profile_id}")
def remove_profile(profile_id: str) -> dict:
    hits = profile_refs(profile_id)
    if hits:
        raise HTTPException(409, f"profile '{profile_id}' is in use: {', '.join(hits)}")
    try:
        delete_profile_def(profile_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    log_event("profile-delete", who="api", detail={"id": profile_id})
    return {"ok": True, "id": profile_id}


@router.post("/sites")
def create_site(body: CreateSiteBody) -> dict:
    try:
        require_id(body.id, what="site")
    except ValueError as exc:
        _http_err(exc)
    if body.id in list_sites():
        raise HTTPException(409, f"site '{body.id}' already exists")
    try:
        if body.site:
            payload = dict(body.site)
            payload["id"] = body.id
            site = SiteConfig.model_validate(payload)
        else:
            if body.topology not in ("A", "B"):
                raise ValueError("topology must be A or B")
            site = default_site(
                body.id,
                label=body.label,
                topology=body.topology,  # type: ignore[arg-type]
                http_base_url=body.http_base_url,
                next_server=body.next_server,
            )
        save_site(site)
        save_machines(site.id, [])
    except (ValueError, ValidationError) as exc:
        _http_err(exc)
    log_event("site-create", who="api", site=site.id)
    return site.model_dump(mode="json")


@router.put("/sites/{site_id}")
def replace_site(site_id: str, body: SiteConfig) -> dict:
    if body.id != site_id:
        raise HTTPException(400, "body.id must match the URL")
    try:
        load_site(site_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    try:
        save_site(body)
    except (ValueError, ValidationError) as exc:
        _http_err(exc)
    log_event("site-update", who="api", site=site_id)
    return body.model_dump(mode="json")


@router.delete("/sites/{site_id}")
def remove_site(site_id: str) -> dict:
    try:
        delete_site(site_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    log_event("site-delete", who="api", site=site_id)
    return {"ok": True, "id": site_id}


@router.post("/sites/{site_id}/profile-instances")
def create_instance(site_id: str, body: InstanceCreateBody) -> dict:
    try:
        site = load_site(site_id)
        require_id(body.name, what="instance")
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ValueError as exc:
        _http_err(exc)
    if body.name in site.profile_instances:
        raise HTTPException(409, f"instance '{body.name}' already exists")
    if body.profile not in load_profile_defs():
        raise HTTPException(400, f"unknown profile '{body.profile}'")
    site.profile_instances[body.name] = ProfileInstance(profile=body.profile, vars=body.vars)
    save_site(site)
    log_event("instance-create", who="api", site=site_id, detail={"name": body.name})
    return site.profile_instances[body.name].model_dump(mode="json")


@router.delete("/sites/{site_id}/profile-instances/{name}")
def remove_instance(site_id: str, name: str) -> dict:
    try:
        site = load_site(site_id)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    if name not in site.profile_instances:
        raise HTTPException(404, f"unknown profile instance '{name}'")
    used = [b for b in site.bindings if b.instance == name]
    if used:
        raise HTTPException(
            409,
            f"instance '{name}' is bound to {len(used)} catalog entries; remove bindings first",
        )
    del site.profile_instances[name]
    save_site(site)
    log_event("instance-delete", who="api", site=site_id, detail={"name": name})
    return {"ok": True, "name": name}


@router.put("/sites/{site_id}/bindings")
def replace_bindings(site_id: str, body: BindingsBody) -> dict:
    try:
        site = load_site(site_id)
        site.bindings = body.bindings
        save_site(site)
    except FileNotFoundError as exc:
        raise HTTPException(404, str(exc)) from exc
    except (ValueError, ValidationError) as exc:
        _http_err(exc)
    log_event("bindings-update", who="api", site=site_id, detail={"count": len(site.bindings)})
    return {"bindings": [b.model_dump(mode="json") for b in site.bindings]}
