"""FastAPI /api/v1 routes."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body, Depends, HTTPException, Request, UploadFile
from fastapi.responses import PlainTextResponse, Response
from pydantic import BaseModel, Field

from multiboot import __version__
from multiboot.dashboard.assets import checksum_file, scan_assets, walk_tree
from multiboot.dashboard.catalog import catalog, template_by_id
from multiboot.dashboard.deploy import apply_copy, deploy_enabled, plan_copy
from multiboot.dashboard.fleet import find_host, list_hosts, probe_all, probe_host
from multiboot.dashboard.environments import (
    append_entry,
    clone_entry,
    delete_entry,
    delete_entries,
    find_entry_index,
    list_entries,
    patch_entry,
    reorder_entries,
    replace_entry,
)
from multiboot.dashboard.preview import preview_boot, preview_dhcp, preview_environment, preview_menu, preview_sftp
from multiboot.dashboard.status import run_checks
from multiboot.dashboard.unattended import list_unattended, read_unattended, write_unattended
from multiboot.dashboard.webhooks import fire
from multiboot.render.all import render_all
from multiboot.schema import (
    DHCPConfig,
    HTTPConfig,
    HostConfig,
    MenuConfig,
    MultibootConfig,
    NetworkConfig,
    SFTPConfig,
    TFTPConfig,
)
from multiboot.store import ConfigStore, config_to_dict

router = APIRouter()


class OrderBody(BaseModel):
    ids: list[str] = Field(min_length=1)


class BulkDeleteBody(BaseModel):
    ids: list[str] = Field(min_length=1)


def get_store(request: Request) -> ConfigStore:
    return request.app.state.store


def _load(store: ConfigStore) -> MultibootConfig:
    try:
        return store.load()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


def _save(store: ConfigStore, cfg: MultibootConfig, event: str = "config.saved") -> MultibootConfig:
    try:
        store.save(cfg)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    fire(event, {"config": str(store.config_path)})
    return cfg


def _bad_request(exc: Exception) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


@router.get("/config")
def get_config(store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    return config_to_dict(_load(store))


@router.put("/config")
def put_config(body: dict[str, Any], store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    try:
        cfg = MultibootConfig.model_validate(body)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return config_to_dict(_save(store, cfg))


@router.get("/settings/network")
def get_network(store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    return _load(store).network.model_dump()


@router.put("/settings/network")
def put_network(body: dict[str, Any], store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    cfg = _load(store)
    try:
        network = NetworkConfig.model_validate(body)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return config_to_dict(_save(store, cfg.model_copy(update={"network": network})))


@router.get("/settings/dhcp")
def get_dhcp(store: ConfigStore = Depends(get_store)) -> dict[str, Any] | None:
    dhcp = _load(store).dhcp
    return dhcp.model_dump() if dhcp else None


@router.put("/settings/dhcp")
def put_dhcp(
    body: dict[str, Any] | None = Body(None), store: ConfigStore = Depends(get_store)
) -> dict[str, Any] | None:
    cfg = _load(store)
    if body is None:
        return config_to_dict(_save(store, cfg.model_copy(update={"dhcp": None})))
    try:
        dhcp = DHCPConfig.model_validate(body)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return config_to_dict(_save(store, cfg.model_copy(update={"dhcp": dhcp})))


@router.get("/settings/tftp")
def get_tftp(store: ConfigStore = Depends(get_store)) -> dict[str, Any] | None:
    tftp = _load(store).tftp
    return tftp.model_dump() if tftp else None


@router.put("/settings/tftp")
def put_tftp(
    body: dict[str, Any] | None = Body(None), store: ConfigStore = Depends(get_store)
) -> dict[str, Any] | None:
    cfg = _load(store)
    if body is None:
        return config_to_dict(_save(store, cfg.model_copy(update={"tftp": None})))
    try:
        tftp = TFTPConfig.model_validate(body)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return config_to_dict(_save(store, cfg.model_copy(update={"tftp": tftp})))


@router.get("/settings/http")
def get_http(store: ConfigStore = Depends(get_store)) -> dict[str, Any] | None:
    http = _load(store).http
    return http.model_dump() if http else None


@router.put("/settings/http")
def put_http(
    body: dict[str, Any] | None = Body(None), store: ConfigStore = Depends(get_store)
) -> dict[str, Any] | None:
    cfg = _load(store)
    if body is None:
        return config_to_dict(_save(store, cfg.model_copy(update={"http": None})))
    try:
        http = HTTPConfig.model_validate(body)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return config_to_dict(_save(store, cfg.model_copy(update={"http": http})))


@router.get("/settings/sftp")
def get_sftp(store: ConfigStore = Depends(get_store)) -> dict[str, Any] | None:
    sftp = _load(store).sftp
    return sftp.model_dump() if sftp else None


@router.put("/settings/sftp")
def put_sftp(
    body: dict[str, Any] | None = Body(None), store: ConfigStore = Depends(get_store)
) -> dict[str, Any] | None:
    cfg = _load(store)
    if body is None:
        return config_to_dict(_save(store, cfg.model_copy(update={"sftp": None})))
    try:
        sftp = SFTPConfig.model_validate(body)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return config_to_dict(_save(store, cfg.model_copy(update={"sftp": sftp})))


class MenuMetaBody(BaseModel):
    title: str
    timeout_ms: int
    default: str


@router.get("/settings/menu")
def get_menu_meta(store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    m = _load(store).menu
    return {"title": m.title, "timeout_ms": m.timeout_ms, "default": m.default}


@router.put("/settings/menu")
def put_menu_meta(body: MenuMetaBody, store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    cfg = _load(store)
    menu = cfg.menu.model_copy(
        update={"title": body.title, "timeout_ms": body.timeout_ms, "default": body.default}
    )
    try:
        MenuConfig.model_validate(menu.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return config_to_dict(_save(store, cfg.model_copy(update={"menu": menu})))


@router.get("/environments")
def get_environments(store: ConfigStore = Depends(get_store)) -> list[dict[str, Any]]:
    return list_entries(_load(store))


@router.post("/environments", status_code=201)
def post_environment(body: dict[str, Any], store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    cfg = _load(store)
    try:
        cfg = append_entry(cfg, body)
    except ValueError as exc:
        raise _bad_request(exc) from exc
    cfg = _save(store, cfg)
    return list_entries(cfg)[-1]


@router.put("/environments/order")
def put_environment_order(body: OrderBody, store: ConfigStore = Depends(get_store)) -> list[dict[str, Any]]:
    cfg = _load(store)
    try:
        cfg = reorder_entries(cfg, body.ids)
    except ValueError as exc:
        raise _bad_request(exc) from exc
    cfg = _save(store, cfg)
    return list_entries(cfg)


@router.post("/environments/bulk-delete")
def post_bulk_delete(body: BulkDeleteBody, store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    cfg = _load(store)
    try:
        cfg = delete_entries(cfg, body.ids)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise _bad_request(exc) from exc
    cfg = _save(store, cfg)
    return {"ok": True, "entries": list_entries(cfg)}


@router.put("/environments/{key}")
def put_environment(
    key: str, body: dict[str, Any], store: ConfigStore = Depends(get_store)
) -> dict[str, Any]:
    cfg = _load(store)
    try:
        idx = find_entry_index(cfg, key)
        cfg = replace_entry(cfg, key, body)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"entry not found: {key}") from exc
    except ValueError as exc:
        raise _bad_request(exc) from exc
    cfg = _save(store, cfg)
    return list_entries(cfg)[idx]


@router.delete("/environments/{key}", status_code=204)
def delete_environment(key: str, store: ConfigStore = Depends(get_store)) -> None:
    cfg = _load(store)
    try:
        cfg = delete_entry(cfg, key)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"entry not found: {key}") from exc
    except ValueError as exc:
        raise _bad_request(exc) from exc
    _save(store, cfg)


@router.get("/assets")
def get_assets(store: ConfigStore = Depends(get_store)) -> list[dict[str, Any]]:
    return scan_assets(_load(store))


@router.post("/render")
def post_render(store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    cfg = _load(store)
    out = store.dist_path
    render_all(cfg, out)
    ts = store.record_render()
    fire("render.completed", {"dist": str(out)})
    paths = sorted(str(p.relative_to(out)) for p in out.rglob("*") if p.is_file())
    return {"dist": str(out), "last_render_time": ts, "files": paths}


class DefaultBody(BaseModel):
    default: str


class PatchBody(BaseModel):
    enabled: bool | None = None
    label: str | None = None


class YamlBody(BaseModel):
    yaml: str


class UnattendedBody(BaseModel):
    content: str


@router.put("/settings/menu/default")
def put_menu_default(body: DefaultBody, store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    cfg = _load(store)
    menu = cfg.menu.model_copy(update={"default": body.default})
    try:
        MenuConfig.model_validate(menu.model_dump())
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return config_to_dict(_save(store, cfg.model_copy(update={"menu": menu})))


@router.put("/settings/general")
def put_general(body: dict[str, Any], store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    cfg = _load(store)
    update: dict[str, Any] = {}
    if "tftp_chain_boot" in body:
        update["tftp_chain_boot"] = bool(body["tftp_chain_boot"])
    if "deploy" in body:
        from multiboot.schema import DeployConfig

        update["deploy"] = DeployConfig.model_validate(body["deploy"]) if body["deploy"] else None
    return config_to_dict(_save(store, cfg.model_copy(update=update)))


@router.post("/environments/{key}/clone", status_code=201)
def post_clone(key: str, store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    cfg = _load(store)
    try:
        cfg = clone_entry(cfg, key)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"entry not found: {key}") from exc
    except ValueError as exc:
        raise _bad_request(exc) from exc
    cfg = _save(store, cfg)
    return list_entries(cfg)[-1]


@router.patch("/environments/{key}")
def patch_environment(
    key: str, body: PatchBody, store: ConfigStore = Depends(get_store)
) -> dict[str, Any]:
    cfg = _load(store)
    patch = body.model_dump(exclude_none=True)
    try:
        idx = find_entry_index(cfg, key)
        cfg = patch_entry(cfg, key, patch)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"entry not found: {key}") from exc
    except ValueError as exc:
        raise _bad_request(exc) from exc
    cfg = _save(store, cfg)
    return list_entries(cfg)[idx]


@router.get("/templates")
def get_templates(store: ConfigStore = Depends(get_store)) -> list[dict[str, Any]]:
    return catalog(_load(store))


@router.get("/preview/menu.ipxe", response_class=PlainTextResponse)
def get_preview_menu(store: ConfigStore = Depends(get_store)) -> str:
    return preview_menu(_load(store))


@router.get("/preview/boot.ipxe", response_class=PlainTextResponse)
def get_preview_boot(store: ConfigStore = Depends(get_store)) -> str:
    return preview_boot(_load(store))


@router.get("/preview/dhcp", response_class=PlainTextResponse)
def get_preview_dhcp(store: ConfigStore = Depends(get_store)) -> str:
    return preview_dhcp(_load(store))


@router.get("/preview/sftp", response_class=PlainTextResponse)
def get_preview_sftp(store: ConfigStore = Depends(get_store)) -> str:
    return preview_sftp(_load(store))


@router.get("/preview/environment/{key}", response_class=PlainTextResponse)
def get_preview_env(key: str, store: ConfigStore = Depends(get_store)) -> str:
    try:
        return preview_environment(_load(store), key)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"entry not found: {key}") from exc


@router.get("/hosts")
def get_hosts(store: ConfigStore = Depends(get_store)) -> list[dict[str, Any]]:
    return list_hosts(_load(store))


@router.get("/hosts/status")
def get_hosts_status(store: ConfigStore = Depends(get_store)) -> list[dict[str, Any]]:
    return probe_all(_load(store))


@router.post("/hosts", status_code=201)
def post_host(body: dict[str, Any], store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    cfg = _load(store)
    try:
        host = HostConfig.model_validate(body)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if any(h.id == host.id for h in cfg.hosts):
        raise HTTPException(status_code=400, detail=f"duplicate host id: {host.id}")
    hosts = list(cfg.hosts) + [host]
    cfg = _save(store, cfg.model_copy(update={"hosts": hosts}))
    return host.model_dump()


@router.put("/hosts/{host_id}")
def put_host(host_id: str, body: dict[str, Any], store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    cfg = _load(store)
    try:
        find_host(cfg, host_id)
        host = HostConfig.model_validate(body)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"host not found: {host_id}") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if host.id != host_id and any(h.id == host.id for h in cfg.hosts):
        raise HTTPException(status_code=400, detail=f"duplicate host id: {host.id}")
    hosts = [host if h.id == host_id else h for h in cfg.hosts]
    _save(store, cfg.model_copy(update={"hosts": hosts}))
    return host.model_dump()


@router.delete("/hosts/{host_id}", status_code=204)
def delete_host(host_id: str, store: ConfigStore = Depends(get_store)) -> None:
    cfg = _load(store)
    try:
        find_host(cfg, host_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"host not found: {host_id}") from exc
    hosts = [h for h in cfg.hosts if h.id != host_id]
    _save(store, cfg.model_copy(update={"hosts": hosts}))


@router.get("/hosts/{host_id}/status")
def get_host_status(host_id: str, store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    cfg = _load(store)
    try:
        host = find_host(cfg, host_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"host not found: {host_id}") from exc
    return probe_host(cfg, host)


@router.post("/validate")
def post_validate(
    body: dict[str, Any] | None = Body(None), store: ConfigStore = Depends(get_store)
) -> dict[str, Any]:
    try:
        if body:
            MultibootConfig.model_validate(body)
        else:
            store.load()
    except Exception as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True}


@router.get("/config/yaml", response_class=PlainTextResponse)
def get_config_yaml(store: ConfigStore = Depends(get_store)) -> str:
    try:
        return store.read_yaml()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/config/yaml")
def put_config_yaml(body: YamlBody, store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    try:
        cfg = store.save_yaml(body.yaml)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    fire("config.saved", {"via": "yaml"})
    return config_to_dict(cfg)


@router.get("/config/backup", response_class=PlainTextResponse)
def get_config_backup(store: ConfigStore = Depends(get_store)) -> str:
    text = store.backup_text()
    if text is None:
        raise HTTPException(status_code=404, detail="no backup")
    return text


@router.get("/config/export")
def export_config(store: ConfigStore = Depends(get_store)) -> Response:
    try:
        text = store.read_yaml()
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return Response(
        content=text,
        media_type="application/yaml",
        headers={"Content-Disposition": "attachment; filename=multiboot.yaml"},
    )


@router.post("/config/import")
async def import_config(
    request: Request,
    store: ConfigStore = Depends(get_store),
    replace: bool = True,
) -> dict[str, Any]:
    content_type = request.headers.get("content-type", "")
    if "multipart" in content_type:
        form = await request.form()
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise HTTPException(status_code=400, detail="file required")
        raw = (await upload.read()).decode("utf-8")
    else:
        raw = (await request.body()).decode("utf-8")
    if not replace:
        raise HTTPException(status_code=400, detail="set replace=true to import")
    try:
        import yaml

        data = yaml.safe_load(raw)
        cfg = MultibootConfig.model_validate(data)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return config_to_dict(_save(store, cfg, "config.imported"))


@router.get("/assets/tree")
def get_assets_tree(store: ConfigStore = Depends(get_store)) -> list[dict[str, Any]]:
    return walk_tree(_load(store))


@router.get("/assets/checksum")
def get_asset_checksum(path: str, store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    try:
        return checksum_file(_load(store), path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise _bad_request(exc) from exc


@router.get("/unattended")
def get_unattended_list(store: ConfigStore = Depends(get_store)) -> list[dict[str, Any]]:
    return list_unattended(_load(store))


@router.get("/unattended/{path:path}")
def get_unattended_file(path: str, store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    try:
        return {"path": path, "content": read_unattended(_load(store), path)}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise _bad_request(exc) from exc


@router.put("/unattended/{path:path}")
def put_unattended_file(
    path: str, body: UnattendedBody, store: ConfigStore = Depends(get_store)
) -> dict[str, Any]:
    try:
        write_unattended(_load(store), path, body.content)
    except ValueError as exc:
        raise _bad_request(exc) from exc
    fire("unattended.saved", {"path": path})
    return {"ok": True, "path": path}


@router.get("/status")
def get_status(store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    return run_checks(store)


@router.get("/deploy/plan")
def get_deploy_plan(store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    cfg = _load(store)
    return {"enabled": deploy_enabled(), "ops": plan_copy(cfg, store)}


@router.post("/deploy/dry-run")
def post_deploy_dry_run(store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    cfg = _load(store)
    return {"enabled": deploy_enabled(), "ops": plan_copy(cfg, store)}


@router.post("/deploy")
def post_deploy(store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    if not deploy_enabled():
        raise HTTPException(
            status_code=403,
            detail="Set MULTIBOOT_ALLOW_DEPLOY=1 to enable copy deploy",
        )
    cfg = _load(store)
    ops = plan_copy(cfg, store)
    if not ops:
        raise HTTPException(status_code=400, detail="no deploy paths configured")
    results = apply_copy(ops)
    fire("deploy.completed", {"ops": len(results)})
    return {"ok": all(r["ok"] for r in results), "results": results}


@router.get("/history")
def get_history(store: ConfigStore = Depends(get_store)) -> list[dict[str, Any]]:
    return store.list_history()


@router.post("/history/{history_id}/restore")
def post_history_restore(history_id: str, store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    try:
        cfg = store.restore_history(history_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    fire("history.restored", {"id": history_id})
    return config_to_dict(cfg)


@router.get("/meta")
def get_meta(request: Request, store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    import os

    return {
        "version": __version__,
        "config_path": str(store.config_path),
        "dist_path": str(store.dist_path),
        "feature_flags": {
            "deploy_enabled": deploy_enabled(),
            "token_required": bool(os.environ.get("MULTIBOOT_TOKEN")),
            "webhook": bool(os.environ.get("MULTIBOOT_WEBHOOK_URL")),
        },
    }


@router.get("/overview")
def get_overview(store: ConfigStore = Depends(get_store)) -> dict[str, Any]:
    cfg = _load(store)
    assets = scan_assets(cfg)
    missing = sum(1 for a in assets if not a["exists"])
    return {
        "title": cfg.menu.title,
        "entry_count": len(cfg.menu.entries),
        "default": cfg.menu.default,
        "dhcp": cfg.dhcp is not None,
        "tftp": cfg.tftp is not None,
        "http": cfg.http is not None,
        "sftp": cfg.sftp is not None,
        "host_count": len(cfg.hosts),
        "missing_assets": missing,
        "last_render_time": store.last_render_time(),
        "http_base_url": cfg.network.http_base_url,
    }
